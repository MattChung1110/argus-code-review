#include "util.h"
#include <cstdio>

int main(int argc, char** argv) {
    char buf[16];
    strcpy(buf, argv[1]);
    gets(buf);
    system(argv[2]);
    return checksum(buf);
}
