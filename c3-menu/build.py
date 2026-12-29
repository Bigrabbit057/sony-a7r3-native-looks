"""Offline ARM build. No USB access, camera writes or automatic deployment."""
import argparse
import hashlib
import json
import shutil
import struct
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parent
CODES=('cc','rvp','nc','grp','grv','user','gold200')
SIZE=2056
USER_SLOT=6

def sha(b):return hashlib.sha256(b).hexdigest()
def md5(b):return hashlib.md5(b).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,d):p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
def require(ok,message):
    if not ok:raise ValueError(message)

def pack_grid(grid):
    """9 x 9 x 5, first axis fastest. Even/odd cells form eight storage groups."""
    require(len(grid)==405 and all(len(row)==3 for row in grid),'Expected 405 x 3 color table')
    require(all(type(v)==int and -64<=v<=63 for row in grid for v in row),'Invalid color coefficient')
    def group(i):
        return (i%9 & 1) + 2*(i//9%9 & 1) + 4*(i//81 & 1)
    packed=bytearray()
    for i in sorted(range(405), key=group):
        lightness,a,b=grid[i]
        packed.extend((b & 127, a & 127, lightness & 127, 0))
    return bytes(packed)

def recipe_packet(doc,slot,*,user=False):
    require(type(slot)==int and 1<=slot<=len(CODES),'Invalid slot')
    require(isinstance(doc,dict),'Expected JSON object')
    if user:
        require(slot==USER_SLOT,'Only USER COLOR can be replaced')
        require(doc.get('schema') in ('r3-c3-fixed-recipe/1','r3-recipe-lab-hsl-draft/2'),'Unsupported local recipe')
    else:
        require(doc['schema']=='r3-c3-fixed-recipe/1' and doc['slot']==slot and
                doc['code']==CODES[slot-1].upper(),'Recipe schema/slot/code mismatch')
    matrix=doc['native_matrix'];grid=doc['grid_absolute'];nodes=doc['gamma_u10']
    require(len(matrix)==3 and all(len(row)==3 for row in matrix),'Expected 3 x 3 matrix')
    require(all(type(v)==int and -4096<=v<=4096 for row in matrix for v in row),'Invalid matrix coefficient')
    require(len(nodes)==96 and all(type(v)==int and 0<=v<=1023 for v in nodes) and nodes==sorted(nodes),'Invalid Gamma curve')
    packed=pack_grid(grid)
    if not user or 'packed_grid_hex' in doc:
        require(bytes.fromhex(doc['packed_grid_hex'])==packed,'Packed table does not match grid_absolute')
    return struct.pack('<4I9h8hH96I',slot,13,0,1,*(v for row in matrix for v in row),*([0]*4+[128]*4),0,*nodes)+packed

def recipe_bank(user_recipe=None):
    packets=[bytes(SIZE)]
    for i,code in enumerate(CODES,1):
        packets.append(recipe_packet(read(ROOT/'recipes'/(code+'.json')),i))
    expected=read(ROOT/'reference/accepted-artifacts.json')['recipe_sha256']
    require(sha(b''.join(packets))==expected,'Bundled recipe bank differs from the public reference')
    if user_recipe is not None:
        doc=json.loads(user_recipe.read_text(encoding='utf-8-sig'))
        packets[USER_SLOT]=recipe_packet(doc,USER_SLOT,user=True)
    return b''.join(packets)

def tool(prefix,name):
    p=prefix/('arm-none-eabi-'+name)
    if not p.is_file():p=p.with_suffix('.exe')
    require(p.is_file(),'Missing ARM tool: '+str(p));return p

def run(args):
    p=subprocess.run([str(x) for x in args],capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stderr or p.stdout)
    if p.stderr.strip():print(p.stderr.strip())

def allocated_sections(p):
    from elftools.elf.elffile import ELFFile
    with p.open('rb') as f:
        e=ELFFile(f)
        return {s.name:dict(size=s['sh_size'],address=s['sh_addr'],type=s['sh_type'],sha256=sha(s.data())) for s in e.iter_sections() if s['sh_flags']&2 or s['sh_type'] in ('SHT_REL','SHT_RELA')}

def build(prefix,out,pins_dir=None,user_recipe=None):
    out.mkdir(parents=True,exist_ok=True)
    bank=recipe_bank(user_recipe)
    (out/'recipes.bin').write_bytes(bank)
    notices=ROOT.parent/'THIRD_PARTY_LICENSES'/'spektrafilm'
    for name in ('SPEKTRAFILM_LICENSE.txt','CHANGELOG.txt'):
        shutil.copyfile(notices/name,out/name)
    if prefix is None:
        report=dict(camera_accessed=False,recipes_only=True,boot_built=False,
                    user_override=user_recipe is not None,bytes=len(bank),sha256=sha(bank))
        save(out/'recipe-report.json',report)
        print(json.dumps(report,indent=2))
        return report
    cc=tool(prefix,'gcc');ld=tool(prefix,'ld');objcopy=tool(prefix,'objcopy')
    src=ROOT/'src/backend'
    flags=['-std=gnu99','-march=armv5te','-marm','-mfloat-abi=soft','-Os','-ffreestanding','-fno-builtin','-fno-common','-fno-pic','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Wall','-Wextra','-Werror','-I'+str(src)]
    objects=[]
    for name in ('gamma_core.c','gamma_hooks.c','meta.S'):
        o=out/(Path(name).stem+'.o');run([cc,*flags,'-c',src/name,'-o',o]);objects.append(o)
    run([ld,'-r','-o',out/'backend.ko',*objects])
    run([objcopy,'-R','.ARM.exidx','-R','.rel.ARM.exidx','-R','.ARM.extab','-R','.rel.ARM.extab',out/'backend.ko'])
    run([cc,*flags,'-nostdlib','-static','-Wl,--build-id=none','-Wl,-z,max-page-size=4096','-Wl,-Ttext=0x10100','-Wl,-e,_start',src/'control.c','-o',out/'control.elf'])
    ui=ROOT/'src/ui'
    run([cc,'-std=gnu99','-mcpu=cortex-a9','-mthumb','-mfloat-abi=soft','-fPIC','-fvisibility=hidden','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-Os','-Wall','-Wextra','-Werror','-nostdlib','-shared','-Wl,--build-id=none','-Wl,--no-undefined','-Wl,-Bsymbolic','-Wl,-z,max-page-size=4096',ui/'overlay_module.c',ui/'overlay_core.c','-lgcc','-o',out/'ui.so'])
    outputs=['backend.ko','control.elf','ui.so','recipes.bin']
    if pins_dir is not None:
        build_boot(cc,out,pins_dir)
        outputs+=['load.elf','launch.elf','worker.sh','bridge.sh','legacy-cs.sh','enabled.template']
    reference=read(ROOT/'reference/accepted-artifacts.json')
    comparison={name:allocated_sections(out/name)==reference['artifacts'][name]['sections'] for name in outputs if name in reference['artifacts']}
    comparison['recipes.bin']=sha((out/'recipes.bin').read_bytes())==reference['recipe_sha256']
    report=dict(camera_accessed=False,recipes_only=False,user_override=user_recipe is not None,
                compiler=subprocess.check_output([str(cc),'--version'],text=True).splitlines()[0],
                matches_accepted_runtime=comparison,boot_built=pins_dir is not None,
                files={n:dict(size=(out/n).stat().st_size,sha256=sha((out/n).read_bytes())) for n in outputs})
    save(out/'build-report.json',report)
    print(json.dumps(report,indent=2))
    require(all(ok or (name=='recipes.bin' and user_recipe is not None) for name,ok in comparison.items()),
            'Build differs from public reference. See build-report.json.')
    return report

def build_boot(cc,out,pins_dir):
    from elftools.elf.elffile import ELFFile
    layout=read(ROOT/'reference/boot-layout.json');boot=ROOT/'src/boot'
    # Full firmware/configuration snapshots are deliberately local inputs.
    blobs=[]
    for p in layout['pins']:
        b=(pins_dir/p['file']).read_bytes()
        require(len(b)==p['size'] and sha(b)==p['sha256'],'Local pin mismatch: '+p['file'])
        blobs.append(b)
    from keystone import Ks,KS_ARCH_ARM,KS_MODE_THUMB
    code=bytes(Ks(KS_ARCH_ARM,KS_MODE_THUMB).asm((boot/'loader.S').read_text(),addr=layout['definitions']['CAVE'])[0])
    require(len(code)<=296,'UI loader exceeds reviewed code cave')
    (out/'loader.bin').write_bytes(code)
    defs=dict(layout['definitions'])
    with (out/'ui.so').open('rb') as f:
        e=ELFFile(f);s={x.name:x['st_value'] for x in e.get_section_by_name('.dynsym').iter_symbols()}
    defs.update(CONTROL=s['r3_ui_control_v1'],LIFECYCLE=s['r3_ui_lifecycle_v1'])
    def cbytes(b):return '{'+','.join(map(str,b))+'}'
    header=['#define MODULE_PATH "'+layout['binding']['path']+'"']+[f'#define {k} {v}u' for k,v in defs.items()]
    header+=['static const unsigned char loader[]='+cbytes((out/'loader.bin').read_bytes())+';']
    header+=[f'static const unsigned char pin_{i}[]='+cbytes(b)+';' for i,b in enumerate(blobs)]
    header+=['static const struct {unsigned address,size,physical;const unsigned char *bytes;} pins[]={']
    header+=['{'+f'{p["address"]}u,{p["size"]}u,{int(p["physical"])},pin_{i}'+'},' for i,p in enumerate(layout['pins'])]
    header+=['};','static const struct {const char *prefix,*path;} map_pins[]={']
    header+=['{"'+f'{m["start"]:08x}-{m["end"]:08x} {m["permissions"]} {m["offset"]:08x} '+'","'+m['path']+'"},' for m in layout['maps']]
    header+=['};'];(out/'boot_pins.h').write_text('\n'.join(header)+'\n',encoding='ascii')
    common=[cc,'-std=gnu99','-mcpu=cortex-a9','-marm','-Os','-Wall','-Wextra','-Werror','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-nostdlib','-Wl,--build-id=none','-T',boot/'link.ld',boot/'start.S']
    run([*common,'-I',out,boot/'boot_loader.c','-lgcc','-o',out/'load.elf'])
    run([*common,boot/'launcher.c','-o',out/'launch.elf'])
    for name in ('load.elf','launch.elf'):
        p=out/name
        if p.stat().st_size%512==0:p.write_bytes(p.read_bytes()+b'\0\0')
    accepted=read(ROOT/'reference/accepted-package.json')['files']
    for name in ('legacy-cs.sh','enabled.template'):shutil.copyfile(boot/name,out/name)
    for name in ('worker.sh','bridge.sh'):
        raw=(boot/name).read_bytes()
        for target,old in accepted.items():
            path=out/target
            if path.is_file():
                b=path.read_bytes();raw=raw.replace(f'{old["size"]} {old["md5"]}'.encode(),f'{len(b)} {md5(b)}'.encode())
        (out/name).write_bytes(raw)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--toolchain-bin',type=Path,help='Directory containing arm-none-eabi-gcc, ld and objcopy (reference: GCC 4.8.3 2014q1)')
    mode.add_argument('--recipes-only',action='store_true',help='Check and pack recipes using Python alone')
    p.add_argument('--user-recipe',type=Path,help='Local fixed recipe or HSL draft for USER COLOR only')
    p.add_argument('--out',type=Path)
    p.add_argument('--pins-dir',type=Path,help='Optional local, hash-matched pin-00.bin ... pin-27.bin; never commit these')
    a=p.parse_args()
    if a.recipes_only and a.pins_dir:p.error('--pins-dir needs --toolchain-bin')
    out=ROOT/'build'
    if a.recipes_only:out=out/'recipes-only'
    if a.user_recipe:out=out/'user'
    try:
        build(a.toolchain_bin.resolve() if a.toolchain_bin else None,(a.out or out).resolve(),
              a.pins_dir.resolve() if a.pins_dir else None,a.user_recipe)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,ImportError) as exc:
        p.error(str(exc))
