#include <sys/stat.h>
extern int __io_putchar(int ch) __attribute__((weak));
extern int __io_getchar(void) __attribute__((weak));


int _close(int __attribute__((unused)) file) {
    return -1;
}

int _getpid(void) {
    return 1;
}

int _kill(int __attribute__((unused)) pid, int __attribute__((unused)) sig) {
    return -1;
}

int _lseek(int __attribute__((unused)) file, int __attribute__((unused)) ptr, int __attribute__((unused)) dir) {
    return 0;
}

int _fstat(int file, struct stat *st) {
    (void) file;
    st->st_mode = S_IFCHR;
    return 0;
}

int _isatty(int file) {
    (void) file;
    return 1;
}

__attribute__((weak)) int _read(int __attribute__((unused)) file, char *ptr, int len) {
    int DataIdx;

    for (DataIdx = 0; DataIdx < len; DataIdx++) {
        *ptr++ = __io_getchar();
    }

    return len;
}

__attribute__((weak)) int _write(int __attribute__((unused)) file, char *ptr, int len) {
    int DataIdx;

    for (DataIdx = 0; DataIdx < len; DataIdx++) {
        __io_putchar(*ptr++);
    }
    return len;
}