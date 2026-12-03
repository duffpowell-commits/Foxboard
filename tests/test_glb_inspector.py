"""Generic GLB fixtures and deterministic inspector checks, without browser dependencies."""
import pathlib, subprocess, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
class Inspector(unittest.TestCase):
    def test_metrics_and_preview(self):
        script = (ROOT/'index.html').read_text().split('/* GLB INSPECTOR START */')[-1].split('/* GLB INSPECTOR END */')[0]
        self.assertIn('function inspectGLB', script)
        js = script + r"""
const assert=require('node:assert/strict');
function glb(j,bin=Buffer.alloc(0)){
  let json=Buffer.from(JSON.stringify(j)); json=Buffer.concat([json,Buffer.alloc((4-json.length%4)%4,32)]);
  const a=Buffer.alloc(20+json.length+(bin.length?8+bin.length:0));
  a.writeUInt32LE(0x46546c67);a.writeUInt32LE(2,4);a.writeUInt32LE(a.length,8);
  a.writeUInt32LE(json.length,12);a.writeUInt32LE(0x4e4f534a,16);json.copy(a,20);
  if(bin.length){a.writeUInt32LE(bin.length,20+json.length);a.writeUInt32LE(0x004e4942,24+json.length);bin.copy(a,28+json.length);}
  return a;
}
function chunk(type,data){
  const name=Buffer.from(type),payload=Buffer.concat([name,data]);let crc=0xffffffff;
  for(const n of payload){crc^=n;for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
  const len=Buffer.alloc(4),sum=Buffer.alloc(4);len.writeUInt32BE(data.length);sum.writeUInt32BE((crc^0xffffffff)>>>0);
  return Buffer.concat([len,payload,sum]);
}
const ihdr=Buffer.alloc(13);ihdr.writeUInt32BE(2048);ihdr.writeUInt32BE(1024,4);ihdr[8]=8;ihdr[9]=6;
const png=Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',ihdr),chunk('IDAT',require('node:zlib').deflateSync(Buffer.alloc((2048*4+1)*1024,0))),chunk('IEND',Buffer.alloc(0))]);
const pos=Buffer.alloc(36);pos.writeFloatLE(1,12);pos.writeFloatLE(1,28);
const bin=Buffer.concat([pos,png,Buffer.alloc((4-png.length%4)%4)]);
const j={asset:{version:'2.0'},buffers:[{byteLength:bin.length}],bufferViews:[{buffer:0,byteLength:36},{buffer:0,byteOffset:36,byteLength:png.length}],accessors:[{bufferView:0,componentType:5126,count:3,type:'VEC3',min:[0,0,0],max:[1,1,0]}],meshes:[{primitives:[{attributes:{POSITION:0}}]}],materials:[{}],images:[{bufferView:1,mimeType:'image/png'}],textures:[{source:0}],nodes:[{mesh:0}]};
const a=glb(j,bin), before=Buffer.from(a);
const m=inspectGLB(a,1024);
assert.equal(m.triangles,1);assert.equal(m.meshes,1);assert.equal(m.materials,1);assert.equal(m.fileBytes,a.length);
assert.equal(m.geometryBytes,36);assert.equal(m.textureBytes,2048*1024*4);assert.equal(m.preview.textureBytes,1024*512*4);assert.deepEqual(a,before);
assert.equal(m.skins,0);assert.equal(m.animations,0);
const rig=structuredClone(j);
const rigBin=Buffer.concat([bin,Buffer.alloc(12),Buffer.alloc(48),Buffer.alloc(64),Buffer.alloc(8),Buffer.alloc(24)]);
rig.buffers[0].byteLength=rigBin.length;
let offset=bin.length;
for(const len of [12,48,64,8,24]){rig.bufferViews.push({buffer:0,byteOffset:offset,byteLength:len});offset+=len;}
rig.accessors.push({bufferView:2,componentType:5121,type:'VEC4',count:3},{bufferView:3,componentType:5126,type:'VEC4',count:3},{bufferView:4,componentType:5126,type:'MAT4',count:1},{bufferView:5,componentType:5126,type:'SCALAR',count:2,min:[0],max:[1]},{bufferView:6,componentType:5126,type:'VEC3',count:2});
for(let i=0;i<3;i++)rigBin.writeFloatLE(1,bin.length+12+i*16);
for(let i=0;i<4;i++)rigBin.writeFloatLE(1,bin.length+60+i*20);
rigBin.writeFloatLE(1,bin.length+128);
rig.meshes[0].primitives[0].attributes.JOINTS_0=1;rig.meshes[0].primitives[0].attributes.WEIGHTS_0=2;
rig.skins=[{joints:[1],skeleton:1,inverseBindMatrices:3}];rig.nodes.push({name:'Generic joint'});rig.nodes[0].skin=0;
rig.animations=[{name:'Generic move',channels:[{sampler:0,target:{node:1,path:'translation'}}],samplers:[{input:4,output:5,interpolation:'LINEAR'}]}];
rig.scenes=[{nodes:[0,1]}];rig.scene=0;
const r=inspectGLB(glb(rig,rigBin));assert.equal(r.skins,1);assert.equal(r.joints,1);assert.equal(r.animations,1);assert.equal(r.animationChannels,1);assert.equal(r.geometryBytes,96);assert.equal(r.skinDetails[0].root,'Generic joint');assert.equal(r.animationDetails[0].name,'Generic move');assert.equal(r.animationDetails[0].durationSeconds,1);
assert.throws(()=>inspectGLB(a.subarray(0,16)),/GLB/);
const invalid=structuredClone(j);invalid.accessors[0].count=100;
assert.throws(()=>inspectGLB(glb(invalid,bin)),/accessor.*bounds/i);
const duplicate=structuredClone(j);duplicate.images.push({...duplicate.images[0]});duplicate.textures.push({source:1});
const d=inspectGLB(glb(duplicate,bin));assert.equal(d.preview.identicalImageBytes,2048*1024*4);
assert.throws(()=>inspectGLB(glb({...j,meshes:[{primitives:[{attributes:{POSITION:99}}]}]},bin)),/accessor/i);
const compressed=structuredClone(j);compressed.extensionsRequired=['KHR_draco_mesh_compression'];
assert.ok(inspectGLB(glb(compressed,bin)).warnings.some(w=>w.includes('KHR_draco')));
console.log('GLB fixture checks PASS');
"""
        result=subprocess.run(['node','-e',js],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        print(result.stdout.strip())
if __name__=='__main__': unittest.main()
