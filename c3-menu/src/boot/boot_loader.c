/* Fixed R3 3.10 bootstrap. Invoked only after the existing CC/RVP worker exits
 * successfully. No address arguments, physical writes, setting writes, dlclose,
 * arbitrary execution, or replacement of nonzero caves. All code/data pins are
 * generated from archived successful v6 captures and the verified UI build. */
typedef unsigned int U;
typedef int I;
#include "boot_pins.h"
void *memset(void *p,int value,U size)
{unsigned char *q=p;U i;for(i=0;i<size;i++)q[i]=(unsigned char)value;return p;}
static I sc(U nr,U a,U b,U c)
{
    register U r0 __asm__("r0")=a;register U r1 __asm__("r1")=b;
    register U r2 __asm__("r2")=c;register U r7 __asm__("r7")=nr;
    __asm__ volatile("svc 0":"+r"(r0):"r"(r1),"r"(r2),"r"(r7):"memory","cc");return (I)r0;
}
static int equal(const void *a,const void *b,U n)
{U i;const unsigned char *x=a,*y=b;for(i=0;i<n;i++)if(x[i]!=y[i])return 0;return 1;}
static U length(const char *s){U i=0;while(s[i])i++;return i;}
static int read_at(I fd,U a,void *p,U n)
{return sc(19,fd,a,0)==(I)a && sc(3,fd,(U)p,n)==(I)n;}
static int match(I fd,U a,const void *p,U n)
{unsigned char b[512];U k;while(n){k=n>512?512:n;if(!read_at(fd,a,b,k)||!equal(b,p,k))return 0;a+=k;p=(const char *)p+k;n-=k;}return 1;}
static int word(I fd,U a,U n){return match(fd,a,&n,4);}
static int file(const char *path,char *b,U n)
{
    I fd=sc(5,(U)path,0,0),got=0,closed;U total=0,tries;
    if(fd<0)return 0;
    /* procfs seq_file may return just one page per read, even when a larger
     * buffer was supplied. Require EOF within both byte and syscall bounds. */
    for(tries=0;tries<128 && total<n-1;tries++) {
        got=sc(3,fd,(U)(b+total),n-1-total);
        if(got<=0)break;
        if((U)got>n-1-total){got=-1;break;}
        total+=(U)got;
    }
    closed=sc(6,fd,0,0);
    if(closed || got!=0 || !total || total>=n-1)return 0;
    b[total]=0;return total;
}
static const char *find(const char *s,const char *wanted)
{U n=length(wanted),i;for(;*s;s++){for(i=0;i<n && s[i] && s[i]==wanted[i];i++){}if(i==n)return s;}return 0;}
static U hex(const char *s)
{U x=0,i;for(i=0;i<8;i++){U a=s[i];if(a>='0'&&a<='9')a-='0';else if(a>='a'&&a<='f')a=a-'a'+10;else return 0;x=(x<<4)|a;}return x;}
static int identity(U *module)
{
    char b[65536];const char *p,*line;U i,n,found=0;
    if(!file("/proc/158/stat",b,1024) || !equal(b,"158 (im.elf) ",13))return 0;
    p=find(b,") ");if(!p)return 0;p+=2;
    for(i=0;i<19;i++){p=find(p," ");if(!p)return 0;p++;}
    if(!equal(p,"125 ",4))return 0;
    if(!file("/proc/158/task/392/stat",b,1024) || !equal(b,"392 (Appframework) ",19))return 0;
    p=find(b,") ");if(!p)return 0;p+=2;
    for(i=0;i<19;i++){p=find(p," ");if(!p)return 0;p++;}
    if(!equal(p,"262 ",4))return 0;
    if(!file("/proc/158/maps",b,sizeof(b)))return 0;
    for(i=0;i<sizeof(map_pins)/sizeof(map_pins[0]);i++) {
        p=find(b,map_pins[i].prefix);if(!p || (p!=b && p[-1]!='\n'))return 0;
        line=find(p,"\n");n=length(map_pins[i].path);
        if(!line || line-p<(I)n || !equal(line-n,map_pins[i].path,n))return 0;
    }
    *module=0;
    for(line=b;*line;line=p+1) {
        p=find(line,"\n");if(!p)return 0;n=p-line;
        if(n>512)return 0;
        /* Any other experimental UI is a refusal, including a RAM trial. */
        for(i=0;i+12<=n;i++)if(equal(line+i,"/tmp_bt/r3ui-",12)) {
            if(n-i!=length(MODULE_PATH) || !equal(line+i,MODULE_PATH,n-i))return 0;
            if(find(line," r-xp 00000000 ")==line+17) {found++;*module=hex(line);}
            break;
        }
    }
    return found<=1;
}
static int pins_ok(I fd,I physical)
{
    U i;for(i=0;i<sizeof(pins)/sizeof(pins[0]);i++)
        if(!match(pins[i].physical?physical:fd,pins[i].address,pins[i].bytes,pins[i].size))return 0;
    return 1;
}
static int event(I fd,U a,U index,U key,U id)
{U v[6];return a>=0x10000 && a<0x70000000-index*68-24 && read_at(fd,a+index*68,v,24)&&v[0]==key&&v[1]==id&&v[3]==id&&!v[5];}
static int input_ready(I fd)
{
    U owner,node,v[12],seen[64],i,j,mask=0;
    if(!read_at(fd,BASE+0x12d4ee8,&owner,4) || owner<0x10000 ||
       !word(fd,owner,BASE+0x12058a0) || !read_at(fd,owner+0x9c,&node,4))return 0;
    for(i=0;node && i<64;i++) {
        if(node<0x10000 || node>0x6fffffd0 || (node&3))return 0;
        for(j=0;j<i;j++)if(seen[j]==node)return 0;
        seen[i]=node;
        if(!read_at(fd,node,v,sizeof(v)) || v[1]!=owner)return 0;
        if(v[5]==2) {
            if((mask&1)||v[7]!=CALLBACK||v[10]<=192||v[10]>256||!event(fd,v[11],192,0x70ec,0x150103e0))return 0;
            mask|=1;
        } else if(v[5]==4) {
            if((mask&2)||v[7]!=NAV_CALLBACK||v[10]!=6||!event(fd,v[11],1,0x1ac,0x15010060))return 0;
            mask|=2;
        } else if(v[7]==CALLBACK && v[10]==4) {
            const U kc[4]={3,0x30,0x1af,0x15};if(mask&4)return 0;
            for(j=0;j<4;j++)if(!event(fd,v[11],j,kc[j],0x15010070+j*16))return 0;
            mask|=4;
        }
        node=v[0];
    }
    return !node && mask==7 && word(fd,BASE+0x12d4ee8,owner);
}
static int write_exact(I fd,U a,const void *before,const void *after,U n)
{
    if(!match(fd,a,before,n)||sc(19,fd,a,0)!=(I)a)return 0;
    /* Never retry a partial executable-code write or publish after it. */
    if(sc(4,fd,(U)after,n)!=(I)n)return 0;
    return match(fd,a,after,n);
}
static void nap(void){U ts[2]={0,100000000};sc(162,(U)ts,0,0);}
static I attempt(void)
{
    I fd=-1,physical=-1,rc=30,written;U module,i,control[20],first,old=POLL,entry=CAVE+1,partial;
    const unsigned char empty[296]={0};
    if(!identity(&module))return 31;
    fd=sc(5,(U)"/proc/158/mem",2,0);if(fd<0)return 32;
    if(module) {
        rc=33;
        if(!match(fd,CAVE,loader,sizeof(loader)) || !word(fd,GOT,POLL))goto done;
        for(i=0;i<50;i++) {
            if(!read_at(fd,module+CONTROL,control,sizeof(control)) ||
               control[0]!=0x49553352 || control[1]!=1 || control[2]!=COOKIE ||
               control[3]!=392 || control[14]!=4 || control[15])goto done;
            first=control[12];nap();
            if(read_at(fd,module+CONTROL,control,sizeof(control)) && control[12]>first &&
               word(fd,module+LIFECYCLE+8,0)) {rc=10;goto done;}
        }
        goto done;
    }
    physical=sc(5,(U)"/dev/mem",4096,0);if(physical<0){rc=34;goto done;}
    if(!pins_ok(fd,physical)){rc=35;goto done;}
    if(!match(fd,CAVE,empty,sizeof(empty)) || !word(fd,GOT,POLL)){rc=36;goto done;}
    /* Bounded readiness window; never retries after publishing any code. */
    for(i=0;i<50;i++){if(input_ready(fd))break;nap();}
    if(i==50){rc=37;goto done;}
    nap();
    if(!identity(&module)||module||!input_ready(fd)||!pins_ok(fd,physical)){rc=38;goto done;}
    if(!write_exact(fd,CAVE,empty,loader,sizeof(loader))){rc=39;goto done;}
    if(!word(fd,GOT,POLL) || sc(19,fd,GOT,0)!=(I)GOT){rc=40;goto done;}
    written=sc(4,fd,(U)&entry,4);
    if(written!=4){
        rc=41;
        if(written>0 && written<4) {
            U mask=(1u<<(written*8))-1;
            partial=(entry&mask)|(old&~mask);
            write_exact(fd,GOT,&partial,&old,4);
        }
        goto recover;
    }
    for(i=0;i<50;i++){if(word(fd,GOT,POLL))break;if(!word(fd,GOT,entry)){rc=42;goto done;}nap();}
    if(i==50){rc=43;goto recover;}
    rc=44;
    if(!identity(&module)||!module)goto done;
    for(i=0;i<50;i++) {
        if(!read_at(fd,module+CONTROL,control,sizeof(control)))goto done;
        if(control[0]==0x49553352 && control[1]==1 && control[2]==COOKIE &&
           control[3]==392 && control[14]==4 && !control[15] && !control[11]) {
            first=control[12];nap();
            if(read_at(fd,module+CONTROL,control,sizeof(control))&&control[12]>first&&!control[15]){rc=0;goto done;}
        }
        nap();
    }
    goto done;
recover:
    /* Only recover our exact published pointer; never replace a foreign slot.
     * The immutable cave and DSO remain resident even if poll was in flight. */
    if(word(fd,GOT,entry))write_exact(fd,GOT,&entry,&old,4);
done:
    if(physical>=0)sc(6,physical,0,0);
    if(fd>=0)sc(6,fd,0,0);
    return rc;
}
void run(U *initial)
{
    I code=initial[0]==1?attempt():64;
    sc(1,code,0,0);for(;;){}
}
