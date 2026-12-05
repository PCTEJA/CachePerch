#include "capacity.h"
#include <ctype.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#define PATH_CAP 4096

static bool join(char *out, const char *a, const char *b) {
    int n = snprintf(out, PATH_CAP, "%s%s", a, b);
    return n >= 0 && n < PATH_CAP;
}

static bool listed(const char *list, const char *word) {
    size_t n = strlen(word);
    for (const char *p = list; *p;) {
        const char *q = strchr(p, ',');
        if (!q) q = p + strlen(p);
        if ((size_t)(q - p) == n && !strncmp(p, word, n)) return true;
        p = *q ? q + 1 : q;
    }
    return false;
}

static bool safe_path(const char *s) {
    size_t n = strlen(s);
    return n && s[0] == '/' && !strstr(s, "/../") && !strstr(s, "/./")
        && !(n >= 3 && !strcmp(s + n - 3, "/..")) && !(n >= 2 && !strcmp(s+n-2, "/."));
}

/* Linux mountinfo escapes whitespace and backslash with three octal digits. */
static bool unescape(char *s) {
    char *out = s;
    for (char *p = s; *p;) {
        if (*p != '\\') { *out++ = *p++; continue; }
        if (p[1] < '0' || p[1] > '3' || p[2] < '0' || p[2] > '7'
            || p[3] < '0' || p[3] > '7') return false;
        int c = (p[1]-'0')*64 + (p[2]-'0')*8 + p[3]-'0';
        if (!c) return false;
        *out++ = (char)c;
        p += 4;
    }
    *out = 0;
    return true;
}

static int scalar(const char *dir, const char *name, uint64_t *value) {
    char path[PATH_CAP], buf[96];
    if (!join(path, dir, name)) return -1;
    FILE *f = fopen(path, "r");
    if (!f) return errno == ENOENT ? 0 : -1;
    bool ok = fgets(buf, sizeof(buf), f) != NULL;
    if (ok) ok = fgetc(f) == EOF && !ferror(f);
    fclose(f);
    if (!ok) return -1;
    buf[strcspn(buf, "\r\n")] = 0;
    if (!strcmp(buf, "max")) return 2;
    return parse_bytes(buf, value) ? 1 : -1;
}

static bool scan_limits(Memory *mem, char *dir, size_t mount_len, bool v2) {
    bool complete = true;
    for (;;) {
        struct stat st;
        if (stat(dir, &st) != 0 || !(st.st_mode & S_IFDIR)) complete = false;
        uint64_t limit = 0, used = 0;
        int l = scalar(dir, v2 ? "/memory.max" : "/memory.limit_in_bytes", &limit);
        if (l == 1) {
            int u = scalar(dir, v2 ? "/memory.current" : "/memory.usage_in_bytes", &used);
            apply_ceiling(mem, u == 1 ? (used < limit ? limit - used : 0) : limit);
            if (u != 1) complete = false;
        } else if (l == 0 && v2) {
            /* A controller not enabled here has no local limit. A visible usage
               counter without the matching limit file is an incomplete snapshot. */
            if (scalar(dir, "/memory.current", &used) != 0 && strlen(dir) != mount_len)
                complete = false;
        } else if (l != 2 || !v2) complete = false;
        if (strlen(dir) <= mount_len) break;
        char *slash = strrchr(dir, '/');
        if (!slash || (size_t)(slash - dir) < mount_len) return false;
        *slash = 0;
    }
    return complete;
}

static bool read_mounts(Memory *mem, const char *proc, const char *prefix,
                        const char *v1, const char *v2) {
    char path[PATH_CAP], line[8192];
    if (!join(path, proc, "/self/mountinfo")) return false;
    FILE *f = fopen(path, "r");
    if (!f) return false;
    bool seen1 = false, seen2 = false, complete = true;
    while (fgets(line, sizeof(line), f)) {
        if (!strchr(line, '\n') && !feof(f)) { complete = false; break; }
        char *sep = strstr(line, " - ");
        if (!sep) { complete = false; continue; }
        *sep = 0;
        char type[32], options[512], root[PATH_CAP], point[PATH_CAP];
        if (sscanf(sep + 3, "%31s %*s %511s", type, options) != 2) continue;
        bool is_v2 = !strcmp(type, "cgroup2");
        if (!is_v2 && (strcmp(type, "cgroup") || !listed(options, "memory"))) continue;
        const char *group = is_v2 ? v2 : v1;
        if (!*group) continue;
        if (sscanf(line, "%*s %*s %*s %4095s %4095s", root, point) != 2
            || !unescape(root) || !unescape(point) || !safe_path(root) || !safe_path(point)) {
            complete = false;
            continue;
        }
        size_t n = strlen(root);
        const char *sub = group;
        if (strcmp(root, "/")) {
            if (strncmp(group, root, n) || (group[n] && group[n] != '/')) continue;
            sub = group + n;
            complete = false;  /* ancestors above the mounted subtree are hidden */
        }
        char mount[PATH_CAP], dir[PATH_CAP];
        if (!join(mount, prefix, point) || !join(dir, mount, !strcmp(sub,"/") ? "" : sub)) {
            complete = false;
            continue;
        }
        if (is_v2) seen2 = true; else seen1 = true;
        if (!scan_limits(mem, dir, strlen(mount), is_v2)) complete = false;
    }
    if (ferror(f)) complete = false;
    fclose(f);
    return complete && (!*v1 || seen1) && (!*v2 || seen2);
}

void probe_linux(Memory *mem, const char *proc, const char *prefix) {
    char path[PATH_CAP], line[PATH_CAP], v1[PATH_CAP] = "", v2[PATH_CAP] = "";
    memset(mem, 0, sizeof(*mem));
    if (!join(path, proc, "/meminfo")) return;
    FILE *f = fopen(path, "r");
    if (f) {
        while (fgets(line, sizeof(line), f)) {
            char key[64], number[32], unit[8];
            uint64_t n;
            if (sscanf(line, "%63[^:]: %31s %7s", key, number, unit) != 3 || strcmp(unit, "kB")
                || !parse_bytes(number, &n) || n > UINT64_MAX / 1024) continue;
            if (!strcmp(key, "MemTotal")) { mem->installed_known = true; mem->installed = n*1024; }
            if (!strcmp(key, "MemAvailable")) {
                mem->available_known = true;
                mem->host_available = n*1024;
                apply_ceiling(mem, n*1024);
            }
        }
        fclose(f);
    }
    if (!join(path, proc, "/self/cgroup") || !(f = fopen(path, "r"))) return;
    bool valid = true, any = false;
    while (fgets(line, sizeof(line), f)) {
        if (!strchr(line, '\n') && !feof(f)) { valid = false; break; }
        line[strcspn(line, "\r\n")] = 0;
        char *a = strchr(line, ':'), *b = a ? strchr(a + 1, ':') : NULL;
        if (!b) { valid = false; break; }
        *a = *b = 0;
        any = true;
        char *dest = !strcmp(line,"0") && !a[1] ? v2 : listed(a+1,"memory") ? v1 : NULL;
        if (dest) {
            if (!safe_path(b+1) || *dest) { valid = false; break; }
            strcpy(dest, b+1); /* bounded by the input line */
        }
    }
    if (ferror(f)) valid = false;
    fclose(f);
    mem->limits_complete = valid && any && read_mounts(mem, proc, prefix, v1, v2);
}
