/*
 * Loopback port scanner for adb-auto — finds adbd's wireless-debug port when
 * the link drops. This file is the readable copy; the canonical source is
 * embedded in the adb-auto script (phone-use/adb-auto). Compile:
 * clang -O2 -o adb_scan adb_scan.c
 *
 * Why not Python threads: 20000 socket setups under the GIL cost ~4.5 s here;
 * epoll costs ~0.1 s, and the remaining ~3 s is kernel-side connect() work
 * that does not parallelize (threads measured no faster). SO_ERROR after
 * EPOLLOUT is what separates a connected port from a refused one — checking
 * writability alone would report every refused socket as open.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/epoll.h>
int main(void) {
    const int LO = 30000, HI = 49999, CHUNK = 4096;
    for (int base = LO; base <= HI; base += CHUNK) {
        int top = base + CHUNK - 1; if (top > HI) top = HI;
        int n = top - base + 1;
        int ep = epoll_create1(0);
        int *fds = malloc(sizeof(int) * n);
        for (int i = 0; i < n; i++) {
            int s = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
            struct sockaddr_in a; memset(&a, 0, sizeof a);
            a.sin_family = AF_INET; a.sin_port = htons(base + i);
            inet_pton(AF_INET, "127.0.0.1", &a.sin_addr);
            connect(s, (struct sockaddr *)&a, sizeof a);
            struct epoll_event ev; ev.events = EPOLLOUT; ev.data.u32 = i;
            epoll_ctl(ep, EPOLL_CTL_ADD, s, &ev);
            fds[i] = s;
        }
        struct epoll_event out[1024];
        int left = n;
        while (left > 0) {
            int r = epoll_wait(ep, out, 1024, 1500);
            if (r <= 0) break;
            for (int k = 0; k < r; k++) {
                int i = out[k].data.u32, s = fds[i];
                int err = 0; socklen_t l = sizeof err;
                getsockopt(s, SOL_SOCKET, SO_ERROR, &err, &l);
                if (err == 0) printf("%d\n", base + i);
                close(s); fds[i] = -1; left--;
            }
        }
        for (int i = 0; i < n; i++) if (fds[i] >= 0) close(fds[i]);
        free(fds); close(ep);
    }
    fflush(stdout);
    return 0;
}
