/* The Linux qualifier links this executable statically so the signed ZIP needs no host mounts. */
#ifdef __linux__
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

int main(int argc, char **argv) {
    struct stat running, member;
    struct statvfs mount;
    if (stat("/proc/self/exe", &running) || stat("/fcs/tool/bin/probe", &member)
            || running.st_dev != member.st_dev || running.st_ino != member.st_ino) return 1;
    if (argc != 2 || stat(argv[1], &member) == 0 || errno != ENOENT) return 7;
    if (statvfs("/fcs/tool", &mount) || !(mount.f_flag & ST_RDONLY)) return 2;
    int fd = open("/fcs/tool/unexpected", O_CREAT | O_EXCL | O_WRONLY, 0600);
    if (fd >= 0) { close(fd); return 3; }
    if (errno != EROFS && errno != EACCES && errno != EPERM) return 4;
    FILE *asset = fopen("/fcs/tool/data/nonce", "r");
    char nonce[33] = {0};
    if (!asset || !fgets(nonce, sizeof(nonce), asset) || fclose(asset)) return 5;
    if (strlen(nonce) != 32 || strspn(nonce, "0123456789abcdef") != 32) return 6;
    printf("{\"nonce\":\"%s\",\"read_only\":true,\"verified_executable\":true,\"host_scratch_hidden\":true}\n", nonce);
    return 0;
}
#else
/* A host without the agreed Linux sandbox must refuse the launch before reaching main. */
int main(void) { return 93; }
#endif
