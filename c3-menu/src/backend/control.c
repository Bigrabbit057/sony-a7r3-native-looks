/* GPL-3.0. RAM-only controller; no settings or startup writes. */
typedef unsigned int u32;
void *memset(void *p,int v,u32 n){u32 i;for(i=0;i<n;i++)((unsigned char *)p)[i]=(unsigned char)v;return p;}
static int sys(u32 n,u32 a,u32 b,u32 c){
 register u32 r0 __asm__("r0")=a,r1 __asm__("r1")=b,r2 __asm__("r2")=c,r7 __asm__("r7")=n;
 __asm__ volatile("svc #0":"+r"(r0):"r"(r1),"r"(r2),"r"(r7):"memory","cc");return (int)r0;
}
static int eq(const char *a,const char *b){while(*a && *a==*b){a++;b++;}return *a==*b;}
static u32 packet[514];
/* report: magic, probe, operation result, selected, generation,
 * preview applied, photo applied, bypassed; all printed as 8-digit hex. */
int main(int argc,char **argv){
 u32 report[8]={0x354c5631,0,0,0,0,0,0,0};int rc=-22,fd,n,i,j;char text[73];
 report[1]=(u32)sys(4,0x7e64,0,0);
 if(report[1]!=0x4c35){report[2]=(u32)-19;goto output;}
 if(argc==2 && eq(argv[1],"status"))rc=0;
 else if(argc==2 && eq(argv[1],"off"))rc=sys(4,0x7e64,0,1);
 else if(argc==4 && eq(argv[1],"apply") && argv[3][0]>='1' && argv[3][0]<='5' && !argv[3][1]){
  u32 slot=argv[3][0]-'0';fd=sys(5,(u32)argv[2],0,0);
  if(fd<0){rc=fd;goto done;}
  n=-1;
  if(sys(19,fd,slot*2056,0)==(int)(slot*2056))n=sys(3,fd,(u32)packet,2056);
  rc=sys(6,fd,0,0);
  if(rc || n!=2056 || packet[0]!=slot){rc=-22;goto done;}
  rc=sys(4,0x7e64,(u32)packet,2056);
 }
done:
 report[2]=(u32)rc;
 for(i=3;i<8;i++)report[i]=(u32)sys(4,0x7e64,0,i-1);
output:
 for(i=0;i<8;i++){for(j=0;j<8;j++)text[i*9+j]="0123456789abcdef"[(report[i]>>(28-j*4))&15];text[i*9+8]=i==7?'\n':' ';}
 sys(4,1,(u32)text,72);return report[2]?1:0;
}
__asm__(".global _start\n_start:\nldr r0,[sp]\nadd r1,sp,#4\nbl main\nmov r7,#1\nsvc #0\n");
