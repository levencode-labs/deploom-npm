/* No model, network traffic, mounts or privileged operations. Each namespace
 * attempt runs in a short-lived child; the parent never changes namespaces. */
#define _GNU_SOURCE
#include <errno.h>
#include <linux/netlink.h>
#include <linux/sched.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>

static void string(const char *s) {
    putchar('"');
    for (; *s; ++s) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') printf("\\%c", c);
        else if (c < 32) printf("\\u%04x", c);
        else putchar(c);
    }
    putchar('"');
}
static void fact(const char *key, const char *value) {
    printf("{\"type\":\"fact\",\"key\":"); string(key);
    printf(",\"value\":"); string(value); puts("}");
}
static void file_fact(const char *key, const char *path) {
    FILE *f = fopen(path, "r"); char value[256] = "UNAVAILABLE";
    if (f) { if (!fgets(value, sizeof value, f)) strcpy(value, "UNAVAILABLE"); fclose(f); }
    value[strcspn(value, "\r\n")] = 0; fact(key, value);
}
static int invoke(int kind) {
    const unsigned long all = CLONE_NEWUSER | CLONE_NEWNS | CLONE_NEWPID | CLONE_NEWIPC | CLONE_NEWNET;
    long result;
    if (kind == 0 || kind == 1 || kind == 2) {
        unsigned long flags = kind == 0 ? CLONE_NEWUSER : kind == 1 ? CLONE_NEWUSER | CLONE_NEWNS : all;
        result = syscall(SYS_clone, flags | SIGCHLD, NULL, NULL, NULL, 0);
        if (result == 0) _exit(0);
        if (result > 0) { int status; if (waitpid((pid_t)result, &status, 0) < 0) return errno; return WIFEXITED(status) && WEXITSTATUS(status) == 0 ? 0 : ECHILD; }
    } else if (kind == 3 || kind == 4) {
        result = unshare(kind == 3 ? CLONE_NEWUSER : all);
    } else if (kind == 5) {
        struct clone_args args = {0}; args.flags = CLONE_NEWUSER; args.exit_signal = SIGCHLD;
        result = syscall(SYS_clone3, &args, sizeof args);
        if (result == 0) _exit(0);
        if (result > 0) { int status; if (waitpid((pid_t)result, &status, 0) < 0) return errno; return WIFEXITED(status) && WEXITSTATUS(status) == 0 ? 0 : ECHILD; }
    } else {
        result = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_ROUTE);
        if (result >= 0) close((int)result); /* Never bind or send a packet. */
    }
    return result < 0 ? errno : 0;
}
int main(void) {
    const char *names[] = {"clone_user", "clone_user_mount", "clone_user_mount_pid_ipc_net", "unshare_user", "unshare_user_mount_pid_ipc_net", "clone3_user", "netlink_route_socket"};
    if (getuid() == 0 || geteuid() == 0) { fputs("non-root diagnostic required\n", stderr); return 2; }
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) < 0) return 3;
    struct utsname kernel; if (uname(&kernel) < 0) return 4;
    fact("kernelRelease", kernel.release); fact("machine", kernel.machine);
    char identity[32]; snprintf(identity, sizeof identity, "%lu", (unsigned long)getuid()); fact("uid", identity);
    file_fact("unprivilegedUsernsClone", "/proc/sys/kernel/unprivileged_userns_clone");
    file_fact("maxUserNamespaces", "/proc/sys/user/max_user_namespaces");
    file_fact("apparmorRestrictUnprivilegedUserns", "/proc/sys/kernel/apparmor_restrict_unprivileged_userns");
    file_fact("lsmProfile", "/proc/self/attr/current");
    file_fact("uidMap", "/proc/self/uid_map");
    file_fact("gidMap", "/proc/self/gid_map");
    FILE *status = fopen("/proc/self/status", "r"); char line[256];
    if (!status) return 5;
    while (fgets(line, sizeof line, status)) {
        char *colon = strchr(line, ':'); if (!colon) continue; *colon = 0;
        if (!strcmp(line, "Seccomp") || !strcmp(line, "Seccomp_filters") || !strcmp(line, "NoNewPrivs") || !strncmp(line, "Cap", 3)) {
            char *value = colon + 1; while (*value == ' ' || *value == '\t') ++value;
            value[strcspn(value, "\r\n")] = 0; fact(line, value);
        }
    }
    fclose(status); fflush(stdout);
    for (int kind = 0; kind < 7; ++kind) {
        pid_t child = fork(); if (child < 0) return 6;
        if (child == 0) {
            alarm(3); int error = invoke(kind);
            printf("{\"type\":\"probe\",\"name\":\"%s\",\"errno\":%d}\n", names[kind], error);
            fflush(stdout); _exit(0);
        }
        int result; if (waitpid(child, &result, 0) < 0 || !WIFEXITED(result) || WEXITSTATUS(result)) return 7;
    }
    return 0;
}
