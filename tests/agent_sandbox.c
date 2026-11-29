#if defined(__APPLE__)
#define _DARWIN_C_SOURCE 1
#elif defined(__linux__)
#define _GNU_SOURCE 1
#else
#define _POSIX_C_SOURCE 200809L
#define _DEFAULT_SOURCE 1
#endif
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "agent_ownership.h"
#include <stdatomic.h>
#ifdef __linux__
#include <grp.h>
#include <limits.h>
#include <linux/audit.h>
#include <linux/capability.h>
#include <linux/filter.h>
#include <linux/landlock.h>
#include <linux/magic.h>
#include <linux/openat2.h>
#include <linux/seccomp.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/random.h>
#include <sys/resource.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#endif
#ifdef __APPLE__
#include <sys/sysctl.h>
#include <sys/wait.h>
#include <poll.h>
#include <signal.h>
#endif
#include "agent_sandbox.h"
#ifdef __APPLE__
/* XNU codesign.h / csr.h ABI, unavailable in the public SDK headers. */
extern int csops(pid_t,unsigned int,void *,size_t) __attribute__((weak_import));
extern int csr_check(unsigned int) __attribute__((weak_import));
static _Atomic int protected_pid;
static int has_environment(const char *data,size_t n) {
    if(n<sizeof(int))return -1;int argc;memcpy(&argc,data,sizeof argc);if(argc<0||argc>65536)return -1;
    const char *p=data+sizeof argc,*end=data+n,*q=memchr(p,0,(size_t)(end-p));if(!q)return -1;p=q+1;
    while(p<end&&!*p)p++;
    for(int i=0;i<argc;i++){q=memchr(p,0,(size_t)(end-p));if(!q)return -1;p=q+1;}
    return p<end&&*p?1:0;
}
#endif
cxf_result agent_sandbox_host_protect(void) {
#if defined(__linux__)
    /* The isolated root and PID namespace protect the host per job. */
    return CXF_OK;
#elif !defined(__APPLE__)
    return CXF_ERR_DEP;
#else
    int pid=(int)getpid();if(atomic_load(&protected_pid)==pid)return CXF_OK;
    if(!csops||!csr_check)return CXF_ERR_DEP;
    errno=0;if(csr_check(1u<<5)==0||errno!=EPERM)return CXF_ERR_DEP;
    unsigned flags=0;if(csops(pid,8,NULL,0)||csops(pid,0,&flags,sizeof flags)||!(flags&0x800u))return CXF_ERR_DEP;
    /* A trusted probe checks the effective kernel behavior, not just a flag. */
    char *data=malloc(262144);if(!data)return CXF_ERR_NOMEM;int channel[2];if(pipe(channel)){free(data);return CXF_ERR_IO;}
    fcntl(channel[0],F_SETFD,FD_CLOEXEC);fcntl(channel[1],F_SETFD,FD_CLOEXEC);pid_t child=fork();
    if(child==0){close(channel[0]);size_t n=262144;int mib[3]={CTL_KERN,KERN_PROCARGS2,pid};int rc=sysctl(mib,3,data,&n,NULL,0);int result=rc?((errno==EPERM||errno==EACCES)?0:-1):has_environment(data,n);(void)write(channel[1],&result,sizeof result);_exit(0);}
    close(channel[1]);bool ok=false;
    if(child>0){struct pollfd p={channel[0],POLLIN,0};int result=-1,status=0;int ready=poll(&p,1,1000);if(ready>0&&read(channel[0],&result,sizeof result)==sizeof result&&result==0)ok=true;if(!ok)kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}if(!WIFEXITED(status)||WEXITSTATUS(status))ok=false;}
    close(channel[0]);free(data);if(!ok)return CXF_ERR_DEP;atomic_store(&protected_pid,pid);return CXF_OK;
#endif
}
#ifdef __APPLE__
static bool emit(AgentSandboxJob *j,const char *fmt,...) {
    va_list args;va_start(args,fmt);int n=vsnprintf(j->profile+j->used,sizeof j->profile-j->used,fmt,args);va_end(args);
    if(n<0||(uint32_t)n>=sizeof j->profile-j->used)return false;j->used+=(uint32_t)n;return true;
}
static bool quoted(AgentSandboxJob *j,const char *v) {
    if(!emit(j,"\""))return false;
    for(const unsigned char *p=(const unsigned char *)v;*p;p++){
        if(*p<32||*p==127)return false;
        if((*p=='"'||*p=='\\')&&!emit(j,"\\"))return false;
        if(!emit(j,"%c",*p))return false;
    }return emit(j,"\"");
}
static bool rule(AgentSandboxJob *j,const char *op,const char *filter,const char *path){return emit(j,"(%s (%s ",op,filter)&&quoted(j,path)&&emit(j,"))\n");}
#endif
static bool canonical(const char *path,char *out){char *v=realpath(path,NULL);if(!v)return false;size_t n=strlen(v);if(n>=AGENT_POLICY_PATH_CAP){free(v);return false;}memcpy(out,v,n+1);free(v);return true;}
static bool binding_dir(const AgentPolicy *policy,const char *path,char *out) {
    if(!path||path[0]!='/')return false;
    for(const unsigned char *p=(const unsigned char *)path;*p;p++)if(*p<32||*p==127||*p==':')return false;
    struct stat st;if(!canonical(path,out)||stat(out,&st)||!S_ISDIR(st.st_mode))return false;
    for(const unsigned char *p=(const unsigned char *)out;*p;p++)if(*p<32||*p==127||*p==':')return false;
    return agent_policy_path(policy,out,".",1,true);
}
static bool bind_environment(AgentSandboxJob *j,const TestSandbox *cfg) {
    if(!cfg->toolchain_bin&&!cfg->sdkroot)return true;
    char bin[AGENT_POLICY_PATH_CAP],sdk[AGENT_POLICY_PATH_CAP];
    if(!binding_dir(cfg->policy,cfg->toolchain_bin,bin)||!binding_dir(cfg->policy,cfg->sdkroot,sdk))return false;
    snprintf(j->pathenv,sizeof j->pathenv,"PATH=%s:/usr/bin:/bin:/usr/sbin:/sbin",bin);
    snprintf(j->sdkenv,sizeof j->sdkenv,"SDKROOT=%s",sdk);return true;
}
static bool child_environment(AgentSandboxJob *j,char *const *env,const char *sandbox_tmp) {
    const bool isolated = sandbox_tmp != NULL;
    unsigned n=0;bool bound=j->pathenv[0]!=0;
    for(unsigned i=0;env[i];i++) {
        if(bound&&(!strncmp(env[i],"PATH=",5)||!strncmp(env[i],"SDKROOT=",8)))continue;
        if(isolated&&(!strncmp(env[i],"TMPDIR=",7)||!strncmp(env[i],"HOME=",5)||!strncmp(env[i],"CLANG_MODULE_CACHE_PATH=",24)||!strncmp(env[i],"DYLD_",5)||!strncmp(env[i],"LD_",3)))continue;
        unsigned reserve=(isolated?3u:0u)+(bound?2u:0u);
        if(n>=511u-reserve)return false;j->env[n++]=env[i];
    }
    if(isolated){
        snprintf(j->tmpenv,sizeof j->tmpenv,"TMPDIR=%s/",sandbox_tmp);snprintf(j->homeenv,sizeof j->homeenv,"HOME=%s",sandbox_tmp);snprintf(j->cacheenv,sizeof j->cacheenv,"CLANG_MODULE_CACHE_PATH=%s/modules",sandbox_tmp);
        j->env[n++]=j->tmpenv;j->env[n++]=j->homeenv;j->env[n++]=j->cacheenv;
    }
    if(bound){j->env[n++]=j->pathenv;j->env[n++]=j->sdkenv;}j->env[n]=NULL;return true;
}
#ifdef __APPLE__
static bool lock_parents(AgentSandboxJob *j,const char *path) {
    char copy[AGENT_POLICY_PATH_CAP];if(strlen(path)>=sizeof copy)return false;strcpy(copy,path);
    while(strrchr(copy,'/')){char *p=strrchr(copy,'/');if(p==copy)break;*p=0;if(!rule(j,"deny file-write-unlink","literal",copy))return false;}
    return true;
}
static bool scan(AgentSandboxJob *j,const AgentPolicy *p,int fd,const char *full,unsigned depth) {
    if(depth>64)return false;int copy=dup(fd);if(copy<0)return false;DIR *d=fdopendir(copy);if(!d){close(copy);return false;}
    bool ok=true;struct dirent *e;errno=0;
    while((e=readdir(d))) {
        if(!strcmp(e->d_name,".")||!strcmp(e->d_name,".."))continue;
        if(++j->entries>65536){ok=false;break;}
        char path[AGENT_POLICY_PATH_CAP];int n=snprintf(path,sizeof path,"%s/%s",full,e->d_name);struct stat st;
        if(n<0||n>=(int)sizeof path||fstatat(fd,e->d_name,&st,AT_SYMLINK_NOFOLLOW)){ok=false;break;}
        /* Names are checked again by the kernel regex, including future files. */
        if(!agent_policy_path(NULL,full,e->d_name,(uint32_t)strlen(e->d_name),S_ISDIR(st.st_mode))){errno=0;continue;}
        if(!agent_policy_stat(p,&st)){
            ok=rule(j,"deny file-read* file-write* file-map-executable","subpath",path)&&lock_parents(j,path);
            if(!ok)break;errno=0;continue;
        }
        if(S_ISDIR(st.st_mode)) {
            int sub=openat(fd,e->d_name,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
            if(sub<0){ok=false;break;}ok=scan(j,p,sub,path,depth+1);close(sub);if(!ok)break;
        }
        errno=0;
    }
    if(errno)ok=false;closedir(d);return ok;
}
#endif
static bool remove_contents(int fd,unsigned depth,uint32_t *count){
    if(depth>64)return false;DIR *d=fdopendir(dup(fd));if(!d)return false;bool ok=true;struct dirent *e;
    while((e=readdir(d))){if(!strcmp(e->d_name,".")||!strcmp(e->d_name,".."))continue;if(++*count>65536){ok=false;break;}
        struct stat st;if(fstatat(fd,e->d_name,&st,AT_SYMLINK_NOFOLLOW)){ok=false;break;}
        if(S_ISDIR(st.st_mode)){int sub=openat(fd,e->d_name,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);if(sub<0){ok=false;break;}bool done=remove_contents(sub,depth+1,count);close(sub);if(!done||unlinkat(fd,e->d_name,AT_REMOVEDIR)){ok=false;break;}}
        else if(unlinkat(fd,e->d_name,0)){ok=false;break;}
    }closedir(d);return ok;
}
bool agent_sandbox_cleanup(AgentSandboxJob *j){
    if(!j->tmp[0])return true;int fd=open(j->tmp,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return false;
    uint32_t count=0;bool ok=remove_contents(fd,0,&count);close(fd);if(ok)ok=rmdir(j->tmp)==0;if(ok)j->tmp[0]=0;return ok;
}
cxf_result agent_sandbox_prepare(AgentSandboxJob *j,const TestSandbox *cfg,const char *root,const char *command,char *const *env) {
    TestSandbox defaults={0};if(!cfg)cfg=&defaults;memset(j,0,sizeof *j);
    if(cfg->mode>TEST_SANDBOX_OFF||(cfg->net!=TEST_NET_DENY&&cfg->net!=TEST_NET_ALLOW)||cfg->reads>4||cfg->writes>4)return CXF_ERR_RANGE;
    if(!bind_environment(j,cfg))return CXF_ERR_RANGE;
    j->executable="/bin/sh";j->argv[0]="sh";j->argv[1]="-c";j->argv[2]=(char *)command;
    if(cfg->mode==TEST_SANDBOX_OFF)return child_environment(j,env,NULL)?CXF_OK:CXF_ERR_RANGE;
#if defined(__linux__)
    if (cfg->net != TEST_NET_DENY || cfg->reads || cfg->writes || cfg->toolchain_bin || cfg->sdkroot)
        return CXF_ERR_RANGE;
    if (!cfg->cgroup_root) return CXF_ERR_DEP;
    return agent_policy_path(cfg->policy, root, ".", 1, true) && child_environment(j,env,"/tmp")
        ? CXF_OK : CXF_ERR_RANGE;
#elif !defined(__APPLE__)
    (void)root;return CXF_ERR_DEP;
#else
    cxf_result host=agent_sandbox_host_protect();if(host!=CXF_OK)return host;
    if(access("/usr/bin/sandbox-exec",X_OK))return CXF_ERR_DEP;
    if(!agent_policy_path(cfg->policy,root,".",1,true))return CXF_ERR_RANGE;
    char real[AGENT_POLICY_PATH_CAP];if(!canonical(root,real))return CXF_ERR_RANGE;
    strcpy(j->tmp,"/private/tmp/cxf-exec-XXXXXX");if(!mkdtemp(j->tmp))return CXF_ERR_IO;
#define REQUIRE(v) do{if(!(v)){agent_sandbox_cleanup(j);return CXF_ERR_RANGE;}}while(0)
    if (ownership_fd() >= 0) {
        struct stat st;
        REQUIRE(!lstat(j->tmp, &st) && ownership_record("sandbox", j->tmp, &st));
    }
    REQUIRE(emit(j,"(version 1)\n(deny default)\n(allow process-exec process-fork file-read-metadata)\n"));
    REQUIRE(emit(j,"(allow sysctl-read (sysctl-name-prefix \"hw.\") (sysctl-name \"kern.argmax\") (sysctl-name \"kern.ostype\") (sysctl-name \"kern.osrelease\") (sysctl-name \"kern.osversion\") (sysctl-name \"kern.version\") (sysctl-name \"kern.maxfilesperproc\"))\n"));
    const char *system[]={"/usr/bin","/usr/lib","/usr/libexec","/usr/share","/bin","/sbin","/System/Library","/System/Volumes/Preboot/Cryptexes/OS/System/Library","/System/Volumes/Preboot/Cryptexes/OS/usr/lib","/Library/Developer/CommandLineTools","/Applications/Xcode.app/Contents",NULL};
    REQUIRE(rule(j,"allow file-read* file-map-executable","literal","/"));
    for(unsigned i=0;system[i];i++)REQUIRE(rule(j,"allow file-read* file-map-executable","subpath",system[i]));
    REQUIRE(rule(j,"allow file-read*","literal","/Library/Preferences/com.apple.dt.Xcode.plist"));
    const char *dev[]={"/dev/null","/dev/zero","/dev/random","/dev/urandom",NULL};
    for(unsigned i=0;dev[i];i++)REQUIRE(rule(j,"allow file-read* file-write*","literal",dev[i]));
    REQUIRE(rule(j,"allow file-read* file-map-executable","subpath",real));
    REQUIRE(rule(j,"allow file-read* file-write* file-map-executable","subpath",j->tmp));
    REQUIRE(rule(j,"deny file-write-unlink","literal",j->tmp));
    char grants[9][AGENT_POLICY_PATH_CAP];strcpy(grants[0],real);unsigned total=1;
    for(unsigned kind=0;kind<2;kind++)for(unsigned i=0;i<(kind?cfg->writes:cfg->reads);i++) {
        const char *path=kind?cfg->write[i]:cfg->read[i];
        REQUIRE(path&&canonical(path,grants[total])&&agent_policy_path(cfg->policy,grants[total],".",1,true));
        REQUIRE(rule(j,kind?"allow file-read* file-write* file-map-executable":"allow file-read* file-map-executable","subpath",grants[total]));total++;
    }
    if(cfg->net==TEST_NET_ALLOW)REQUIRE(emit(j,"(allow network*)\n"));
    /* Denials follow all grants: grants never relax protected names/paths. */
    char regex[512];for(uint32_t i=0;i<agent_policy_sensitive_patterns();i++) {
        REQUIRE(agent_policy_sensitive_regex(i,regex,sizeof regex));
        REQUIRE(emit(j,"(deny file-read* file-write* file-map-executable (regex #\"%s\"))\n",regex));
    }
    REQUIRE(emit(j,"(deny file-link)\n"));
    if(cfg->policy)for(unsigned i=0;i<cfg->policy->files;i++) {
        REQUIRE(rule(j,"deny file-read* file-write* file-map-executable","subpath",cfg->policy->file[i].path));
        REQUIRE(lock_parents(j,cfg->policy->file[i].path));
    }
    for(unsigned i=0;i<total;i++) {
        int fd=open(grants[i],O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);REQUIRE(fd>=0);
        bool ok=scan(j,cfg->policy,fd,grants[i],0);close(fd);REQUIRE(ok);
    }
    REQUIRE(child_environment(j,env,j->tmp));
    j->executable="/usr/bin/sandbox-exec";j->argv[0]="sandbox-exec";j->argv[1]="-p";j->argv[2]=j->profile;j->argv[3]="/bin/sh";j->argv[4]="-c";j->argv[5]=(char *)command;return CXF_OK;
#undef REQUIRE
#endif
}

#ifdef __linux__
/* Outside the job: a supervisor watches the host lifetime pipe and owns the
 * cgroup. Inside the job: a namespace init owns/reaps the shell and its tree. */
enum { REPORT_FD = 3, LIFETIME_FD = 4 };
enum { READY = 1, COMMAND_STATUS, CLEANED, SETUP_ERROR };
enum { SETUP_CGROUP = 1, SETUP_NAMESPACE, SETUP_FILESYSTEM, SETUP_RESTRICTIONS, SETUP_EXEC };
typedef struct LinuxReport { int type, value; } LinuxReport;
typedef struct LinuxCgroup { int parent, dir; char name[64]; } LinuxCgroup;

static bool write_all(int fd, const void *data, size_t size) {
    const char *p = data;
    while (size != 0) {
        ssize_t n = write(fd, p, size);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        p += n;
        size -= (size_t)n;
    }
    return true;
}

static ssize_t read_retry(int fd, void *buf, size_t size) {
    ssize_t n;
    do { n = read(fd, buf, size); } while (n < 0 && errno == EINTR);
    return n;
}

static bool write_at(int dir, const char *name, const char *value) {
    int fd = openat(dir, name, O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return false;
    bool ok = write_all(fd, value, strlen(value));
    return close(fd) == 0 && ok;
}

static bool write_pid(int dir, const char *name, pid_t pid) {
    char value[32];
    snprintf(value, sizeof value, "%ld\n", (long)pid);
    return write_at(dir, name, value);
}

static void linux_report(int type, int value) {
    LinuxReport msg = { type, value };
    (void)write_all(REPORT_FD, &msg, sizeof msg);
}

static void linux_setup_error(int stage) {
    linux_report(SETUP_ERROR, stage);
    _exit(126);
}

static bool cgroup_prepare(LinuxCgroup *g, const char *root) {
    struct statfs fs;
    g->parent = open(root, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (g->parent < 0 || fstatfs(g->parent, &fs) || fs.f_type != CGROUP2_SUPER_MAGIC)
        return false;
    unsigned long long nonce;
    if (getrandom(&nonce, sizeof nonce, 0) != sizeof nonce) return false;
    snprintf(g->name, sizeof g->name, "cxf-test-%ld-%016llx", (long)getpid(), nonce);
    if (mkdirat(g->parent, g->name, 0700)) {
        g->name[0] = 0;
        return false;
    }
    g->dir = openat(g->parent, g->name, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    return g->dir >= 0 &&
           write_at(g->dir, "cpu.max", "100000 100000\n") &&
           write_at(g->dir, "memory.max", "536870912\n") &&
           write_at(g->dir, "memory.swap.max", "0\n") &&
           write_at(g->dir, "memory.oom.group", "1\n") &&
           write_at(g->dir, "pids.max", "64\n") &&
           write_at(g->dir, "cgroup.kill", "1\n");
}

static bool cgroup_remove(const LinuxCgroup *g) {
    if (g->dir >= 0) close(g->dir);
    if (g->parent < 0) return true;
    bool ok = g->name[0] == 0;
    for (unsigned i = 0; !ok && i < 200; i++) {
        ok = unlinkat(g->parent, g->name, AT_REMOVEDIR) == 0;
        if (ok || errno != EBUSY) break;
        (void)poll(NULL, 0, 10);
    }
    close(g->parent);
    return ok;
}

static bool linux_unshare(void) {
    uid_t uid = getuid();
    gid_t gid = getgid();
    if (uid != geteuid() || gid != getegid()) return false;
    if (uid == 0 && setgroups(0, NULL)) return false;
    if (unshare(CLONE_NEWUSER | CLONE_NEWNS | CLONE_NEWPID | CLONE_NEWNET |
                CLONE_NEWIPC | CLONE_NEWUTS)) return false;

    char map[64];
    snprintf(map, sizeof map, "0 %lu 1\n", (unsigned long)uid);
    if (!write_at(AT_FDCWD, "/proc/self/uid_map", map) ||
        !write_at(AT_FDCWD, "/proc/self/setgroups", "deny\n")) return false;
    snprintf(map, sizeof map, "0 %lu 1\n", (unsigned long)gid);
    return write_at(AT_FDCWD, "/proc/self/gid_map", map) &&
           mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) == 0;
}

#define SNAPSHOT_BYTES (64u * 1024u * 1024u)
typedef struct Snapshot {
    const AgentPolicy *policy;
    const char *root;
    uint32_t entries;
    size_t bytes;
} Snapshot;

static bool snapshot_file(Snapshot *s, int from, int to, const struct stat *before) {
    if (before->st_size < 0 || (uintmax_t)before->st_size > SNAPSHOT_BYTES - s->bytes)
        return false;
    size_t left = (size_t)before->st_size;
    s->bytes += left;
    char buf[16384];
    while (left) {
        ssize_t n = read_retry(from, buf, left < sizeof buf ? left : sizeof buf);
        if (n <= 0 || !write_all(to, buf, (size_t)n)) return false;
        left -= (size_t)n;
    }
    struct stat after;
    return fstat(from, &after) == 0 && agent_policy_stat(s->policy, &after) &&
           after.st_size == before->st_size &&
           after.st_ctim.tv_sec == before->st_ctim.tv_sec &&
           after.st_ctim.tv_nsec == before->st_ctim.tv_nsec;
}

static bool snapshot_tree(Snapshot *s, int from, int to, const char *rel, unsigned depth) {
    DIR *dir = fdopendir(from); /* owns from, including the failure path below */
    if (!dir) { close(from); return false; }
    bool ok = depth <= 64;
    while (ok) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) { ok = errno == 0; break; }
        const char *name = entry->d_name;
        if (!strcmp(name, ".") || !strcmp(name, "..")) continue;
        if (++s->entries > 8192) { ok = false; break; }

        char relative[512];
        int len = snprintf(relative, sizeof relative, "%s%s%s", rel, *rel ? "/" : "", name);
        if (len < 0 || len >= (int)sizeof relative) { ok = false; break; }

        /* Examine an O_PATH descriptor before opening data. This keeps device
         * nodes and FIFOs inert, even if a workspace entry changes concurrently. */
        struct open_how how = {
            .flags = O_PATH | O_CLOEXEC,
            .resolve = RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_XDEV,
        };
        int node = (int)syscall(SYS_openat2, from, name, &how, sizeof how);
        if (node < 0) {
            if (errno == ELOOP || errno == EXDEV || errno == ENOENT) continue;
            ok = false;
            break;
        }
        struct stat st;
        if (fstat(node, &st)) { close(node); ok = false; break; }
        const bool isdir = S_ISDIR(st.st_mode);
        if ((!isdir && !S_ISREG(st.st_mode)) || !agent_policy_stat(s->policy, &st) ||
            !agent_policy_path_canonical(s->policy, s->root, relative, (uint32_t)len, isdir)) {
            close(node);
            continue;
        }
        char held[64];
        snprintf(held, sizeof held, "/proc/self/fd/%d", node);
        int input = open(held, O_RDONLY | O_CLOEXEC | O_NONBLOCK | (isdir ? O_DIRECTORY : 0));
        close(node);
        if (input < 0) { ok = false; break; }
        int output = -1;
        if (isdir) {
            if (mkdirat(to, name, 0755) == 0)
                output = openat(to, name, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
        } else {
            output = openat(to, name, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600 | (st.st_mode & 0111));
        }
        if (output < 0) {
            close(input);
            ok = false;
        } else {
            if (isdir) ok = snapshot_tree(s, input, output, relative, depth + 1);
            else {
                ok = snapshot_file(s, input, output, &st);
                close(input);
            }
            if (close(output)) ok = false;
        }
    }
    closedir(dir);
    return ok;
}

static bool bind_readonly(const char *source, const char *target, unsigned long extra) {
    return mount(source, target, NULL, MS_BIND, NULL) == 0 &&
           mount(NULL, target, NULL, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | extra, NULL) == 0;
}

static bool linux_root(const char *mountpoint, const char *root, const AgentPolicy *policy) {
    char real[AGENT_POLICY_PATH_CAP];
    if (!canonical(root, real) || !agent_policy_path_canonical(policy, real, ".", 1, true))
        return false;
    struct open_how select = { .flags = O_RDONLY | O_DIRECTORY | O_CLOEXEC,
                              .resolve = RESOLVE_NO_SYMLINKS };
    int from = (int)syscall(SYS_openat2, AT_FDCWD, real, &select, sizeof select);
    if (from < 0) return false;
    int to = -1;
    if (mount("tmpfs", mountpoint, "tmpfs", MS_NOSUID | MS_NODEV, "size=96m,nr_inodes=16384,mode=0755") == 0 &&
        chdir(mountpoint) == 0 && mkdir("work", 0755) == 0)
        to = open("work", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (to < 0) { close(from); return false; }
    Snapshot s = { .policy = policy, .root = real };
    bool copied = snapshot_tree(&s, from, to, "", 0);
    close(to);
    if (!copied || mkdir("tmp", 0700) || mkdir("usr", 0755) || mkdir("dev", 0755) || mkdir("etc", 0755) ||
        mount("tmpfs", "tmp", "tmpfs", MS_NOSUID | MS_NODEV, "size=64m,nr_inodes=8192,mode=0700"))
        return false;

    /* The trusted base image supplies the system toolchain. Avoid recursive
     * binds, home directories, /usr/local, procfs, sysfs and host IPC paths. */
    const char *const system[] = {
        "/usr/bin", "/usr/sbin", "/usr/include", "/usr/lib", "/usr/lib64", "/usr/libexec",
        "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc/alternatives", NULL,
    };
    for (const char *const *p = system; *p; p++) {
        struct stat st;
        if (stat(*p, &st)) {
            if (errno == ENOENT) continue;
            return false;
        }
        if (!S_ISDIR(st.st_mode) || mkdir(*p + 1, 0755) || !bind_readonly(*p, *p + 1, MS_NODEV))
            return false;
    }
    int nullfile = open("dev/null", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (nullfile < 0) return false;
    close(nullfile);
    return bind_readonly("/dev/null", "dev/null", 0) &&
           mount(NULL, mountpoint, NULL, MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV, NULL) == 0 &&
           chroot(".") == 0 && chdir("/work") == 0;
}

static bool landlock_rule(int rules, const char *path, uint64_t access) {
    int fd = open(path, O_PATH | O_CLOEXEC);
    if (fd < 0) return false;
    struct landlock_path_beneath_attr rule = { .allowed_access = access, .parent_fd = fd };
    bool ok = syscall(SYS_landlock_add_rule, rules, LANDLOCK_RULE_PATH_BENEATH, &rule, 0) == 0;
    close(fd);
    return ok;
}

static bool linux_landlock(void) {
    /* ABI 3 covers every file right through TRUNCATE (bit 14). */
    const uint64_t all = (1ULL << 15) - 1;
    const uint64_t readable = LANDLOCK_ACCESS_FS_EXECUTE | LANDLOCK_ACCESS_FS_READ_FILE |
                              LANDLOCK_ACCESS_FS_READ_DIR;
    uint64_t handled = all;
    if (syscall(SYS_landlock_create_ruleset, NULL, 0, LANDLOCK_CREATE_RULESET_VERSION) < 3)
        return false;
    int rules = (int)syscall(SYS_landlock_create_ruleset, &handled, sizeof handled, 0);
    if (rules < 0) return false;
    bool ok = landlock_rule(rules, "/", readable) &&
              landlock_rule(rules, "/tmp", all) &&
              landlock_rule(rules, "/dev/null", LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_WRITE_FILE) &&
              syscall(SYS_landlock_restrict_self, rules, 0) == 0;
    close(rules);
    return ok;
}

static bool linux_seccomp(void) {
#if (defined(__aarch64__) || defined(__x86_64__)) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#if defined(__aarch64__)
#define NATIVE_AUDIT_ARCH AUDIT_ARCH_AARCH64
#else
#define NATIVE_AUDIT_ARCH AUDIT_ARCH_X86_64
#endif
#define SC_ERR(err) (SECCOMP_RET_ERRNO | (err))
#define SC_DENY(nr, err) BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_##nr, 0, 1), \
                         BPF_STMT(BPF_RET | BPF_K, SC_ERR(err))
    struct sock_filter filter[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, NATIVE_AUDIT_ARCH, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
#if defined(__x86_64__)
        BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, 0x40000000, 0, 1), /* x32 */
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
#endif
        SC_DENY(socket, EPERM),
        SC_DENY(socketpair, EPERM),
        SC_DENY(io_uring_setup, EPERM),
        SC_DENY(unshare, EPERM),
        SC_DENY(setns, EPERM),
        SC_DENY(chroot, EPERM),
        SC_DENY(ptrace, EPERM),
        SC_DENY(process_vm_readv, EPERM),
        SC_DENY(process_vm_writev, EPERM),
        SC_DENY(pidfd_getfd, EPERM),
        SC_DENY(bpf, EPERM),
        SC_DENY(perf_event_open, EPERM),
        SC_DENY(add_key, EPERM),
        SC_DENY(request_key, EPERM),
        SC_DENY(keyctl, EPERM),
        SC_DENY(clone3, ENOSYS), /* libc can retry with clone, whose flags can be checked. */
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_clone, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[0])),
        BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, CLONE_NEWUSER | CLONE_NEWNS | CLONE_NEWPID |
                 CLONE_NEWNET | CLONE_NEWIPC | CLONE_NEWUTS | CLONE_NEWCGROUP | CLONE_PARENT, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SC_ERR(EPERM)),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
#undef SC_DENY
#undef SC_ERR
#undef NATIVE_AUDIT_ARCH
    struct sock_fprog prog = { .len = sizeof filter / sizeof *filter, .filter = filter };
    return prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog, 0L, 0L) == 0;
#else
    return false;
#endif
}

static bool linux_restrict(void) {
    const struct rlimit core = { 0, 0 };
    if (setrlimit(RLIMIT_CORE, &core) || prctl(PR_SET_DUMPABLE, 0L, 0L, 0L, 0L) ||
        prctl(PR_SET_NO_NEW_PRIVS, 1L, 0L, 0L, 0L)) return false;
    for (unsigned cap = 0; cap < 64; cap++) {
        if (prctl(PR_CAPBSET_DROP, (unsigned long)cap, 0L, 0L, 0L) && errno != EINVAL)
            return false;
    }
    struct __user_cap_header_struct header = { .version = _LINUX_CAPABILITY_VERSION_3 };
    struct __user_cap_data_struct caps[2] = {{0}, {0}};
    return syscall(SYS_capset, &header, caps) == 0 && linux_landlock() && linux_seccomp();
}

static pid_t wait_retry(pid_t child, int *status, int options) {
    pid_t n;
    do { n = waitpid(child, status, options); } while (n < 0 && errno == EINTR);
    return n;
}

static void namespace_init(const AgentSandboxJob *job, const char *mountpoint,
                           const char *root, const AgentPolicy *policy) {
    if (getpid() != 1) linux_setup_error(SETUP_NAMESPACE);
    if (!linux_root(mountpoint, root, policy)) linux_setup_error(SETUP_FILESYSTEM);
    if (!linux_restrict()) linux_setup_error(SETUP_RESTRICTIONS);
    linux_report(READY, 0);
    pid_t command = fork();
    if (command == 0) {
        close(REPORT_FD);
        (void)signal(SIGPIPE, SIG_DFL);
        execve(job->executable, job->argv, job->env);
        _exit(127);
    }
    if (command < 0) linux_setup_error(SETUP_EXEC);
    int status;
    /* PID 1 also reaps orphaned grandchildren. On exit, the kernel tears
     * down the PID namespace even if children changed session or group. */
    pid_t child;
    do { child = wait_retry(-1, &status, 0); } while (child > 0 && child != command);
    if (child == command) linux_report(COMMAND_STATUS, status);
    _exit(child == command ? 0 : 126);
}

static void namespace_launch(const AgentSandboxJob *job, const TestSandbox *cfg,
                             const char *mountpoint, const char *root, int gate) {
    char go;
    if (read_retry(gate, &go, 1) != 1 || syscall(SYS_close_range, LIFETIME_FD, UINT_MAX, 0) ||
        !linux_unshare()) linux_setup_error(SETUP_NAMESPACE);
    pid_t init = fork();
    if (init < 0) linux_setup_error(SETUP_NAMESPACE);
    if (init == 0) namespace_init(job, mountpoint, root, cfg->policy);
    int status;
    _exit(init > 0 && wait_retry(init, &status, 0) == init && WIFEXITED(status) ? WEXITSTATUS(status) : 126);
}

static bool linux_supervisor_fds(int output, int report, int lifetime) {
    int out_copy = fcntl(output, F_DUPFD_CLOEXEC, 5);
    int report_copy = fcntl(report, F_DUPFD_CLOEXEC, 5);
    int lifetime_copy = fcntl(lifetime, F_DUPFD_CLOEXEC, 5);
    int input = open("/dev/null", O_RDONLY | O_CLOEXEC);
    return out_copy >= 0 && report_copy >= 0 && lifetime_copy >= 0 && input >= 0 &&
           dup2(input, STDIN_FILENO) >= 0 && dup2(out_copy, STDOUT_FILENO) >= 0 &&
           dup2(out_copy, STDERR_FILENO) >= 0 && dup2(report_copy, REPORT_FD) >= 0 &&
           dup2(lifetime_copy, LIFETIME_FD) >= 0 && syscall(SYS_close_range, 5u, UINT_MAX, 0) == 0;
}

static void linux_supervise(const AgentSandboxJob *job, const TestSandbox *cfg,
                            const char *root, int output, int report, int lifetime) {
    sigset_t unblocked;
    sigemptyset(&unblocked);
    if (setsid() < 0 || signal(SIGPIPE, SIG_IGN) == SIG_ERR || signal(SIGCHLD, SIG_DFL) == SIG_ERR ||
        sigprocmask(SIG_SETMASK, &unblocked, NULL) || !linux_supervisor_fds(output, report, lifetime))
        _exit(126);
    LinuxCgroup group = { .parent = -1, .dir = -1 };
    char mountpoint[] = "/tmp/cxf-test-XXXXXX";
    int status = 126 << 8;
    bool directory = false, ok = true;
    if (!cgroup_prepare(&group, cfg->cgroup_root)) {
        linux_report(SETUP_ERROR, SETUP_CGROUP);
    } else if (!(directory = mkdtemp(mountpoint) != NULL)) {
        linux_report(SETUP_ERROR, SETUP_FILESYSTEM);
    } else {
        int gate[2];
        if (pipe2(gate, O_CLOEXEC) == 0) {
            pid_t child = fork();
            if (child == 0) {
                close(gate[1]);
                namespace_launch(job, cfg, mountpoint, root, gate[0]);
            }
            close(gate[0]);
            struct pollfd host = { LIFETIME_FD, POLLIN, 0 };
            bool start = child > 0 && poll(&host, 1, 0) == 0 &&
                         write_pid(group.dir, "cgroup.procs", child) &&
                         write_all(gate[1], "1", 1);
            close(gate[1]);
            if (child > 0) {
                pid_t waited;
                if (!start) {
                    linux_report(SETUP_ERROR, SETUP_CGROUP);
                    (void)kill(child, SIGKILL);
                }
                while ((waited = wait_retry(child, &status, WNOHANG)) == 0 &&
                       poll(&host, 1, 10) == 0) {}
                ok = write_at(group.dir, "cgroup.kill", "1\n");
                if (waited == 0 && ok) {
                    for (unsigned i = 0; waited == 0 && i < 200; i++) {
                        (void)poll(NULL, 0, 10);
                        waited = wait_retry(child, &status, WNOHANG);
                    }
                }
                ok = ok && waited == child;
            } else linux_report(SETUP_ERROR, SETUP_EXEC);
        } else linux_report(SETUP_ERROR, SETUP_EXEC);
    }
    if (!cgroup_remove(&group)) ok = false;
    if (directory && rmdir(mountpoint)) ok = false;
    linux_report(CLEANED, ok ? status : -1);
    _exit(ok ? 0 : 126);
}

cxf_result agent_sandbox_linux_spawn(AgentLinuxSandbox *run, const AgentSandboxJob *job,
                                    const TestSandbox *cfg, const char *root,
                                    const int output[2], pid_t *pid) {
    int life[2], report[2];
    if (pipe2(life, O_CLOEXEC) != 0) return CXF_ERR_IO;
    if (pipe2(report, O_CLOEXEC | O_NONBLOCK) != 0) {
        close(life[0]); close(life[1]);
        return CXF_ERR_IO;
    }
    *pid = fork();
    if (*pid == 0) {
        close(life[1]); close(report[0]); close(output[0]);
        linux_supervise(job, cfg, root, output[1], report[1], life[0]);
    }
    close(life[0]); close(report[1]);
    if (*pid < 0) {
        close(life[1]); close(report[0]);
        return CXF_ERR_IO;
    }
    run->lifetime = life[1];
    run->report = report[0];
    return CXF_OK;
}

void agent_sandbox_linux_stop(AgentLinuxSandbox *run) {
    if (run->lifetime >= 0) { close(run->lifetime); run->lifetime = -1; }
}

cxf_result agent_sandbox_linux_finish(AgentLinuxSandbox *run, int *status, bool *io_error) {
    agent_sandbox_linux_stop(run);
    LinuxReport msg;
    bool ready = false;
    int actual = -1, cleanup = -1, stage = 0;
    while (read_retry(run->report, &msg, sizeof msg) == sizeof msg) {
        if (msg.type == READY) ready = true;
        if (msg.type == COMMAND_STATUS) actual = msg.value;
        if (msg.type == CLEANED) cleanup = msg.value;
        if (msg.type == SETUP_ERROR) stage = msg.value;
    }
    close(run->report);
    if (!ready || stage) {
        const char *const stages[] = {
            "startup", "cgroup", "namespace", "filesystem", "restrictions", "launch",
        };
        const char *reason = stage > 0 && (size_t)stage < sizeof stages / sizeof *stages ? stages[stage] : stages[0];
        fprintf(stderr, "[test.run] Linux isolation refused (%s)\n", reason);
        return cleanup < 0 ? CXF_ERR_IO : CXF_ERR_DEP;
    }
    *status = actual >= 0 ? actual : cleanup >= 0 ? cleanup : 126 << 8;
    if (cleanup < 0 || (actual < 0 && !WIFSIGNALED(*status))) *io_error = true;
    return CXF_OK;
}
#endif
