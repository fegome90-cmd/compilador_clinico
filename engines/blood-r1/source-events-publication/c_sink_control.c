#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#ifdef PROBE
extern void blood_source_probe_b_hit(uint32_t id);
#define HIT() blood_source_probe_b_hit(1u)
#else
#define HIT() ((void)0)
#endif
int main(int argc,char **argv) {
   if(argc!=2)return 2;
   if(strcmp(argv[1],"pre-reject")==0)return 2;
   const int fd=open("tmp",O_CREAT|O_EXCL|O_WRONLY,0600);
   if(fd<0)return 70;
   HIT();
   if(write(fd,"abc\n",4)!=4||fsync(fd)!=0){ close(fd); unlink("tmp"); return 70; }
   if(close(fd)!=0||renameat(AT_FDCWD,"tmp",AT_FDCWD,"target")!=0){unlink("tmp");return 70;}
   const int d=open(".",O_RDONLY|O_DIRECTORY);
   if(d<0)return 70;
   const int r=fsync(d);close(d);
   HIT();
   return r==0?0:70;
}
