/* UI-thread-only check of a one-boot backend receipt and all ten actual
 * route/identity patches. The file cannot supply arbitrary read addresses.
 * Publication and resident module ownership belong to the guarded loader.
 */
struct nc_receipt {
    u32 magic,version,count;
    u32 lengths[10];
    unsigned char expected[10][112];
};
static struct nc_receipt nc_receipt;
static int nc_backend_ready(void)
{
    static const u32 offsets[10]={
        0x0514af6,0x0505d9e,0x050543c,0x05024aa,0x0513e30,
        0x0413768,0x0411338,0x04134ca,0x048a05c,0x0a7d1c2};
    static const u32 lengths[10]={10,10,8,12,12,102,8,8,112,84};
    unsigned char first[112],second[112],extra;
    u32 i,j,address,nc,space[2];int fd,ok=1;
    if(!read_byte(0x0107075e,&nc) || nc!=3)return 0;
    fd=life_sys(5,(u32)"/tmp_bt/r3-nc-ready.bin",0,0);
    if(fd<0)return 0;
    if(life_sys(3,fd,(u32)&nc_receipt,sizeof(nc_receipt))!=(int)sizeof(nc_receipt) ||
       life_sys(3,fd,(u32)&extra,1)!=0)ok=0;
    if(life_sys(6,fd,0,0))ok=0;
    if(!ok || nc_receipt.magic!=0x3352434eu || nc_receipt.version!=3 || nc_receipt.count!=10)return 0;
    for(i=0;i<10;i++)if(nc_receipt.lengths[i]!=lengths[i])return 0;
    fd=life_sys(5,(u32)"/dev/mem",4096,0);
    if(fd<0)return 0;
    for(i=0;i<5 && ok;i++) {
        address=0x035c6000u+offsets[i];
        if(life_sys(19,fd,address,0)!=(int)address || life_sys(3,fd,(u32)first,lengths[i])!=(int)lengths[i] ||
           life_sys(19,fd,address,0)!=(int)address || life_sys(3,fd,(u32)second,lengths[i])!=(int)lengths[i])ok=0;
        else for(j=0;j<lengths[i];j++)if(first[j]!=second[j] || first[j]!=nc_receipt.expected[i][j])ok=0;
    }
    /* Native sRGB field, sampled twice immediately before the request. */
    if(life_sys(19,fd,0x045f86dc,0)!=0x045f86dc || life_sys(3,fd,(u32)&space[0],4)!=4 ||
       life_sys(19,fd,0x045f86dc,0)!=0x045f86dc || life_sys(3,fd,(u32)&space[1],4)!=4)ok=0;
    if(life_sys(6,fd,0,0))ok=0;
    if(!ok || space[0] || space[1])return 0;
    for(i=5;i<10;i++) {
        const volatile unsigned char *p=(const volatile unsigned char *)((i<8?view_base:native_base)+offsets[i]);
        for(j=0;j<lengths[i];j++)first[j]=p[j];
        barrier();
        for(j=0;j<lengths[i];j++)if(first[j]!=p[j] || first[j]!=nc_receipt.expected[i][j])return 0;
    }
    return 1;
}
