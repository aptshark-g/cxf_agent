"""Terminal editor for the role messages of one launcher window."""
from collections import deque
from dataclasses import dataclass
import curses
import json
import select
import sys
import unicodedata

from launcher_context import MAX_DOCUMENT, checked, decode_document

ROLES = {'system': '提示词', 'user': '用户', 'assistant': '助手'}
ENTER = ('\n', '\r', curses.KEY_ENTER)
ESC = '\x1b'


def printable(ch):
    if ch == '\t':
        return '    '
    if ch.isprintable() or unicodedata.category(ch).startswith('M'):
        return ch
    return '�'


def width(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def wrapped(text, columns):
    """Visual rows (start, end, safe text); offsets index the original string."""
    rows = []
    start = used = 0
    pieces = []
    for i, ch in enumerate(text):
        if ch == '\n':
            rows.append((start, i, ''.join(pieces)))
            start, used, pieces = i+1, 0, []
            continue
        part = printable(ch)
        size = sum(map(width, part))
        if pieces and used+size > columns:
            rows.append((start, i, ''.join(pieces)))
            start, used, pieces = i, 0, []
        pieces.append(part)
        used += size
    rows.append((start, len(text), ''.join(pieces)))
    return rows


@dataclass
class Paste:
    text: str
    too_large: bool = False


class Screen:
    def __init__(self, win):
        self.win = win
        self.pending = deque()
        # Periodically give Python a chance to deliver SIGHUP/SIGTERM while
        # waiting inside wget_wch. Exit on a detached or closed terminal.
        win.timeout(200)
        self.poll = select.poll()
        self.poll.register(sys.stdin,select.POLLHUP | select.POLLERR)

    def read(self):
        while True:
            try:
                return self.win.get_wch()
            except curses.error:
                if self.poll.poll(0):
                    raise EOFError

    def key(self, paste_limit=MAX_DOCUMENT):
        if self.pending:
            return self.pending.popleft()
        key = self.read()
        if key == '\x03':
            return ESC
        if key != ESC:
            return key
        # ncurses decodes navigation keys. Recognize the additional bracketed
        # paste markers so newlines, tabs and control keys in a paste are data.
        self.win.timeout(80)
        seen = []
        sequences = {'[200~':'paste','[A':curses.KEY_UP,'[B':curses.KEY_DOWN,
                     '[C':curses.KEY_RIGHT,'[D':curses.KEY_LEFT,'[H':curses.KEY_HOME,
                     '[F':curses.KEY_END,'[3~':curses.KEY_DC,'[5~':curses.KEY_PPAGE,
                     '[6~':curses.KEY_NPAGE}
        try:
            while True:
                seen.append(self.win.get_wch())
                if not isinstance(seen[-1],str):
                    break
                seq = ''.join(seen)
                if seq in sequences:
                    if sequences[seq] != 'paste':
                        return sequences[seq]
                    break
                if not any(s.startswith(seq) for s in sequences):
                    break
        except curses.error:
            pass
        finally:
            self.win.timeout(200)
        if seen != list('[200~'):
            self.pending.extend(seen)
            return ESC
        end = ESC + '[201~'
        tail, chars, size = deque(), [], 0
        self.win.keypad(False)
        try:
            while True:
                ch = self.read()
                if not isinstance(ch, str):
                    continue
                tail.append(ch)
                if len(tail) > len(end):
                    char = tail.popleft()
                    size += len(char.encode())
                    if size <= paste_limit:
                        chars.append(char)
                if len(tail) == len(end) and ''.join(tail) == end:
                    break
        finally:
            self.win.keypad(True)
        return Paste(''.join(chars).replace('\r\n','\n').replace('\r','\n'), size > paste_limit)

    def line(self, y, text, attr=0):
        height, cols = self.win.getmaxyx()
        if not 0 <= y < height or cols < 2:
            return
        parts, total = [], 0
        for ch in text:
            part = printable(ch)
            total += sum(map(width,part))
            if total >= cols:
                break
            parts.append(part)
        self.win.addstr(y, 0, ''.join(parts), attr)

    def frame(self, title, hint, cursor=False):
        self.win.erase()
        try:
            curses.curs_set(int(cursor))
        except curses.error:
            pass
        height, cols = self.win.getmaxyx()
        self.line(0,title,curses.A_BOLD)
        self.line(height-1,hint,curses.A_REVERSE)
        return max(1,height-3), max(4,cols-2)

    def choose(self, title, options, selected=0):
        while True:
            space, _ = self.frame(title,'↑ ↓ 选择   回车确定   Esc 返回')
            top = max(0,selected-space+1)
            for i in range(top,min(top+space,len(options))):
                self.line(2+i-top,('› ' if i == selected else '  ')+options[i],
                          curses.A_REVERSE if i == selected else 0)
            key = self.key()
            if key == ESC:
                return None
            if key in ENTER:
                return selected
            if key == curses.KEY_UP:
                selected = max(0,selected-1)
            elif key == curses.KEY_DOWN:
                selected = min(len(options)-1,selected+1)
            elif key == curses.KEY_HOME:
                selected = 0
            elif key == curses.KEY_END:
                selected = len(options)-1

    def text(self, title, original, single=False, *, parse=None):
        value, pos, top, button = original, len(original), 0, False
        limit = 2 * MAX_DOCUMENT if parse else MAX_DOCUMENT
        marked = False
        undo = deque(maxlen=16)
        notice = ''
        while True:
            hint = '【完成】 回车确定   Tab 继续编辑   Esc 取消' if button else '回车换行   Tab 完成   Ctrl+A 全选   Ctrl+Z 撤销   Esc 取消'
            if single and not button:
                hint = '回车确定   Esc 取消'
            space, cols = self.frame(title,notice or hint,not button)
            rows = wrapped(value,cols)
            idx = next(i for i in range(len(rows)-1,-1,-1) if rows[i][0] <= pos)
            top = max(0,min(max(top,idx-space+1),idx))
            for i in range(top,min(len(rows),top+space)):
                self.line(1+i-top,rows[i][2],curses.A_REVERSE if marked else 0)
            advance = sum(width(c) for ch in value[rows[idx][0]:pos] for c in printable(ch))
            if not button:
                height, columns = self.win.getmaxyx()
                self.win.move(min(height-1,1+idx-top),min(columns-1,advance))
            key = self.key(limit)
            notice = ''
            if key == ESC:
                return None
            if key == '\t':
                button = not button
                continue
            if key in ENTER and (button or single):
                try:
                    return parse(value.encode()) if parse else value
                except ValueError as exc:
                    notice = str(exc)
                    button = False
                    continue
            if button:
                continue
            if key == '\x01':
                marked = True
                continue
            if key == '\x1a' and undo:
                value,pos = undo.pop()
                marked = False
                continue
            if key == curses.KEY_LEFT:
                pos = max(0,pos-1)
            elif key == curses.KEY_RIGHT:
                pos = min(len(value),pos+1)
            elif key == curses.KEY_HOME:
                pos = value.rfind('\n',0,pos)+1
            elif key in (curses.KEY_END,'\x05'):
                end = value.find('\n',pos)
                pos = len(value) if end < 0 else end
            elif key in (curses.KEY_UP,curses.KEY_DOWN):
                other = min(len(rows)-1,max(0,idx+(-1 if key == curses.KEY_UP else 1)))
                if other != idx:
                    pos, end, _ = rows[other]
                    cells = 0
                    while pos < end:
                        size = sum(map(width,printable(value[pos])))
                        if cells+size > advance:
                            break
                        cells += size
                        pos += 1
                    # A soft-wrap boundary belongs to the following visual row.
                    if other+1 < len(rows) and pos == rows[other+1][0]:
                        pos -= 1
            else:
                start = end = pos
                if isinstance(key,Paste):
                    if key.too_large or '\x00' in key.text or (single and '\n' in key.text):
                        notice = '粘贴内容无效或过长，原文已保留'
                        continue
                    insert = key.text
                elif key in (curses.KEY_BACKSPACE,'\x7f','\b'):
                    start,insert = max(0,pos-1),''
                elif key == curses.KEY_DC:
                    end,insert = min(len(value),pos+1),''
                elif key in ENTER:
                    insert = '\n'
                elif isinstance(key,str) and (key.isprintable() or unicodedata.category(key).startswith('M')):
                    insert = key
                else:
                    continue
                if marked:
                    start,end = 0,len(value)
                updated = value[:start]+insert+value[end:]
                if len(updated.encode()) > limit:
                    notice = f'文本超过 {limit//1024} KiB，原文已保留'
                    continue
                elif updated != value:
                    undo.append((value,pos))
                    value,pos = updated,start+len(insert)
            marked = False

    def preview(self, title, messages, prefix_note, send=False, raw=False):
        top = 0
        body = (json.dumps(messages,ensure_ascii=False,indent=2) if raw else
                '\n'.join(f'【{ROLES[m["role"]]}】\n{m["content"]}' for m in messages))
        while True:
            hint = '↑ ↓ 滚动   回车确认发送一次   Esc 返回' if send else '↑ ↓ 滚动   回车或 Esc 返回'
            space, cols = self.frame(title,hint)
            lines = [row[2] for row in wrapped(prefix_note,cols)]
            lines.extend(row[2] for row in wrapped(body,cols))
            limit = max(0,len(lines)-space)
            top = min(top,limit)
            for i, line in enumerate(lines[top:top+space]):
                self.line(1+i,line)
            key = self.key()
            if key == ESC or key in ENTER:
                return send and key in ENTER
            if key in (curses.KEY_DOWN,curses.KEY_NPAGE):
                top = min(limit,top+(space if key == curses.KEY_NPAGE else 1))
            elif key in (curses.KEY_UP,curses.KEY_PPAGE):
                top = max(0,top-(space if key == curses.KEY_PPAGE else 1))


def change_message(screen, messages):
    if not messages:
        raise ValueError('当前没有消息，可先写一条')
    labels = [f'{i+1}  {ROLES[m["role"]]}  {m["content"].split(chr(10),1)[0]}' for i,m in enumerate(messages)]
    index = screen.choose('选择要修改的消息',labels)
    if index is None:
        return messages
    msg = messages[index]
    action = screen.choose(labels[index],['编辑正文','修改角色','上移','下移','删除消息'])
    result = list(messages)
    if action == 0:
        text = screen.text('编辑'+ROLES[msg['role']],msg['content'])
        if text is not None:
            result[index] = dict(msg,content=text)
    elif action == 1:
        roles = ['user','assistant'] if index else ['system','user','assistant']
        role = screen.choose('消息角色',[ROLES[r] for r in roles],roles.index(msg['role']))
        if role is not None:
            result[index] = dict(msg,role=roles[role])
    elif action in (2,3):
        dest = index + (-1 if action == 2 else 1)
        if 0 <= dest < len(result):
            result[index],result[dest] = result[dest],result[index]
    elif action == 4 and screen.choose('删除这条消息？',['保留','删除']) == 1:
        result.pop(index)
    return result


def compose(screen, context, target, *, raw=False):
    original = context.messages
    draft = original
    raw_preview = raw
    undo = deque(maxlen=16)
    choices = ['写消息','预览并发送','编辑提示词','修改已有消息','预览全部消息','保存草稿并返回',
               '编辑原始 JSON','撤销上一步','保存快照','恢复快照','恢复窗口初始状态','退出编辑器']
    selected, notice = 0, ''
    while True:
        selected = choices.index('编辑原始 JSON') if raw else screen.choose(notice or f'{target} · 上下文编辑器',choices,selected)
        raw = False
        notice = ''
        action = choices[selected] if selected is not None else '退出编辑器'
        candidate = draft
        try:
            if action == '退出编辑器':
                if draft == original or screen.choose('放弃尚未应用的修改？',['继续编辑','放弃修改']) == 1:
                    return None
                selected = 0
            elif action == '写消息':
                text = screen.text('写消息','')
                if text is not None:
                    candidate = [*draft,{'role':'user','content':text}]
            elif action == '编辑提示词':
                has_prompt = bool(draft and draft[0]['role'] == 'system')
                text = screen.text('编辑提示词',draft[0]['content'] if has_prompt else '')
                if text is not None:
                    candidate = [{'role':'system','content':text}, *draft[int(has_prompt):]]
            elif action == '修改已有消息':
                candidate = change_message(screen,draft)
            elif action == '编辑原始 JSON':
                doc = json.dumps(draft,ensure_ascii=False,indent=2)
                edited = screen.text('原始 JSON · messages',doc,parse=decode_document)
                if edited is not None:
                    candidate = edited
                    raw_preview = True
                    notice = context.prefix_note(edited)
                    selected = choices.index('预览并发送' if edited and edited[-1]['role']=='user' else '保存草稿并返回')
            elif action == '预览全部消息':
                screen.preview('上下文预览 · '+target,draft,context.prefix_note(draft),raw=raw_preview)
            elif action == '保存草稿并返回':
                return 'save',draft
            elif action == '预览并发送':
                if not draft or draft[-1]['role'] != 'user':
                    raise ValueError('发送前请先写一条用户消息')
                if screen.preview('确认发送到 '+target,draft,context.prefix_note(draft),send=True,raw=raw_preview):
                    return 'send',draft
            elif action == '撤销上一步':
                if undo:
                    draft = undo.pop()
                else:
                    notice = '没有可撤销的修改'
                continue
            elif action == '保存快照':
                name = screen.text('为当前草稿命名','',single=True)
                if name is not None:
                    context.save_snapshot(name,draft)
                    notice = '已保存快照 '+name
            elif action == '恢复快照':
                names = context.snapshots()
                if not names:
                    raise ValueError('当前窗口没有快照')
                index = screen.choose('选择要恢复的快照',names)
                if index is not None:
                    candidate = context.load_snapshot(names[index])
            elif action == '恢复窗口初始状态':
                if screen.choose('清空当前窗口草稿和回看，返回 Agent？',['保留现状','恢复初始']) == 1:
                    return 'reset',None
            if candidate != draft:
                checked(candidate)
                undo.append(draft)
                draft = candidate
                if action == '写消息':
                    selected = choices.index('预览并发送')
        except (ValueError,OSError) as exc:
            notice = str(exc)


def open_editor(context, target, *, raw=False):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('内置编辑器需要交互终端，可在 Finder 双击 cxf.command 打开')
    def run(win):
        if not curses.tigetstr('cup'):
            raise ValueError('此终端不支持定位光标，可用 /ctx external')
        curses.raw()
        win.keypad(True)
        if hasattr(curses,'set_escdelay'):
            curses.set_escdelay(90)
        sys.stdout.write('\033[?2004h')
        sys.stdout.flush()
        try:
            return compose(Screen(win),context,target,raw=raw)
        finally:
            sys.stdout.write('\033[?2004l')
            sys.stdout.flush()
            curses.noraw()
    try:
        return curses.wrapper(run)
    except curses.error as exc:
        raise ValueError(f'终端无法显示编辑器（{exc}），可用 /ctx external') from None
