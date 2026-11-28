/* Fixed Linux ARM EABI launch guard. Never touches camera state or proc memory. */
typedef unsigned int U;typedef int I;typedef unsigned long long Q;
static I sc(U nr,U a,U b,U c){register U r0 __asm__("r0")=a;register U r1 __asm__("r1")=b;register U r2 __asm__("r2")=c;register U r7 __asm__("r7")=nr;__asm__ volatile("svc 0":"+r"(r0):"r"(r1),"r"(r2),"r"(r7):"memory","cc");return (I)r0;}
__attribute__((noreturn)) static void die(U code){sc(1,code,0,0);for(;;){}}
void run(U *initial){I fd,rc;Q st[13];U i;char *argv[]={"/bin/ash","/setting/r3-simple-boot-20261128/worker.sh",0};char *env[]={"PATH=/bin:/sbin:/usr/bin:/usr/sbin","LC_ALL=C",0};
 if(initial[0]!=1)die(64);
 /* ARM asm/fcntl.h overrides O_NOFOLLOW to octal0100000. */
 fd=sc(5,(U)"/tmp_bt/r3-simple-boot.lock",2|0100|0100000,0600);if(fd<0)die(70);if(fd!=3)die(69);
 for(i=0;i<13;i++)st[i]=0;
 rc=sc(197,fd,(U)st,0);if(rc!=0)die(71);
 /* ARM EABI stat64 st_mode is u32 at byte16, struct extent104. */
 if((((U*)st)[4]&0170000)!=0100000)die(72);
 rc=sc(143,fd,2|4,0);if(rc==-11)die(75);if(rc!=0)die(73);
 if(fd!=9){rc=sc(63,fd,9,0);if(rc!=9)die(74);rc=sc(6,fd,0,0);if(rc!=0)die(76);}
 /* No CLOEXEC or unlock: all descendants retain the same locked description. */
 sc(11,(U)"/bin/ash",(U)argv,(U)env);die(77);
}
