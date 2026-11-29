"""Editable text conversations owned by an individual launcher window."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from inference_gateway import json_bytes, strict_json

DEFAULT_PROMPT = '你是一个对话助手。请用用户的语言直接回答问题。'
MAX_MESSAGES = 128
MAX_REQUEST = 16 * 1024 - 1
MAX_DOCUMENT = 128 * 1024


def checked(messages):
    if not isinstance(messages, list) or len(messages) > MAX_MESSAGES:
        raise ValueError('上下文须为最多 128 条消息的数组')
    for i, msg in enumerate(messages):
        if (not isinstance(msg, dict) or set(msg) != {'role', 'content'}
                or msg['role'] not in ('system', 'user', 'assistant')
                or (i and msg['role'] == 'system')
                or not isinstance(msg['content'], str) or '\x00' in msg['content']):
            raise ValueError(f'第 {i+1} 条消息需要 role 和文本 content，system 只能放在开头')
    if len(json_bytes(messages)) > MAX_DOCUMENT:
        raise ValueError('编辑内容超过 128 KiB')
    return messages


def decode_document(body):
    if len(body) > 2 * MAX_DOCUMENT:
        raise ValueError('JSON 文档过大')
    try:
        return checked(strict_json(body))
    except json.JSONDecodeError as exc:
        raise ValueError(f'JSON 第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}') from None
    except RecursionError:
        raise ValueError('JSON 嵌套过深') from None


class WindowContext:
    def __init__(self, folder, name, profile):
        identity = json.dumps([name, profile], sort_keys=True, ensure_ascii=False).encode()
        self.folder = folder/'secrets'/'contexts'/hashlib.sha256(identity).hexdigest()
        self.active = False
        self.last_sent = None
        self.messages = [{'role':'system', 'content':DEFAULT_PROMPT}]

    def replace(self, messages):
        self.messages = checked(messages)
        self.active = True

    def prefix_note(self, draft):
        previous = self.last_sent if self.last_sent is not None else self.messages
        label = '上次成功发送的对话' if self.last_sent is not None else '打开时的草稿'
        shared = next((i for i, (a,b) in enumerate(zip(previous,draft)) if a != b),
                      min(len(previous),len(draft)))
        if shared < min(len(previous),len(draft)):
            change = f'首改第 {shared+1} 条'
        elif len(draft) > shared:
            change = f'尾部新增 {len(draft)-shared} 条'
        elif len(previous) > shared:
            change = f'尾部删除 {len(previous)-shared} 条'
        else:
            change = '全部消息相同'
        return f'对比{label}：开头 {shared} 条相同，{change}'

    def edit(self):
        editor = shlex.split(os.environ.get('VISUAL') or os.environ.get('EDITOR') or 'vi')
        if not editor:
            raise ValueError('编辑器命令为空')
        with tempfile.TemporaryDirectory(prefix='cxf-context-') as folder:
            path = Path(folder)/'messages.local.json'
            path.write_text(json.dumps(self.messages, indent=2, ensure_ascii=False), encoding='utf-8')
            subprocess.run([*editor, str(path)], check=True)
            with path.open('rb') as f:
                updated = decode_document(f.read(2 * MAX_DOCUMENT + 1))
            self.replace(updated)

    def snapshots(self):
        return sorted(p.name.removesuffix('.local.json') for p in self.folder.glob('*.local.json')
                      if not p.name.startswith('.'))

    def save_snapshot(self, name, messages):
        path = self.snapshot_path(name)
        self.folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.folder, prefix='.pending-', suffix='.local.json', delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                tmp.write(json_bytes({'version':1, 'messages':checked(messages)}))
                tmp.flush()
                os.fsync(tmp.fileno())
                os.link(temp,path)
            except FileExistsError:
                raise ValueError('同名快照已存在，请换一个名称') from None
            finally:
                temp.unlink(missing_ok=True)

    def load_snapshot(self, name):
        path = self.snapshot_path(name)
        if not path.is_file():
            raise ValueError('当前窗口没有该快照')
        with path.open('rb') as f:
            body = f.read(2 * MAX_DOCUMENT + 1)
        if len(body) > 2 * MAX_DOCUMENT:
            raise ValueError('快照过大')
        try:
            data = strict_json(body)
        except RecursionError:
            raise ValueError('快照嵌套过深') from None
        if not isinstance(data, dict) or data.get('version') != 1:
            raise ValueError('快照版本无效')
        return checked(data.get('messages'))

    def command(self, cmd, arg):
        if cmd == '/snapshot':
            if not arg:
                print('快照：' + ('、'.join(self.snapshots()) or '无'))
                return
            if not self.active:
                raise ValueError('先进入 /chat 或编辑上下文')
            self.save_snapshot(arg,self.messages)
            print('已保存快照 ' + arg)
        elif cmd == '/restore':
            self.replace(self.load_snapshot(arg))
            print('已恢复快照 ' + arg + '，可继续编辑或发送')
        elif cmd == '/prompt' and arg:
            tail = self.messages[1:] if self.messages and self.messages[0]['role']=='system' else self.messages
            self.replace([{'role':'system', 'content':arg}, *tail])
            print('已更新 system 提示词')
        elif cmd == '/prompt':
            print(self.messages[0]['content'] if self.messages and self.messages[0]['role']=='system' else '无 system 消息')
        elif cmd == '/ctx' and not arg:
            print(json.dumps(self.messages, ensure_ascii=False, indent=2))
        elif cmd == '/ctx' and arg == 'external':
            self.edit()
            print('已更新对话草稿')
        elif cmd == '/ctx' and arg.startswith('set '):
            self.replace(decode_document(arg[4:].encode()))
            print('已更新对话草稿')
        else:
            raise ValueError('用 /ctx 预览、/ctx edit 编辑，或 /ctx set [消息数组] 替换')

    def snapshot_path(self, name):
        if not re.fullmatch(r'[\w-]{1,48}', name):
            raise ValueError('快照名称使用 1–48 个字母、数字、下划线或短横线')
        return self.folder/(name+'.local.json')

    def submit(self, worker, text=None):
        messages = self.messages if text is None else [*self.messages, {'role':'user','content':text}]
        checked(messages)
        if not messages or messages[-1]['role'] != 'user':
            raise ValueError('请添加一条 user 消息后再发送')
        if len(messages) >= MAX_MESSAGES:
            raise ValueError('请先编辑精简上下文，为本轮回复留一个位置')
        payload = json_bytes(messages)
        if len(payload) > MAX_REQUEST:
            raise ValueError('本轮消息超过 16 KiB，请先编辑精简上下文')
        reply = worker.chat(payload)
        self.replace([*messages, {'role':'assistant','content':reply}])
        self.last_sent = messages
        return reply
