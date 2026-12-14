from pathlib import Path
import bpy,sys,addon_utils,json,hashlib
mod='bl_ext.user_default.bonsai'
if not addon_utils.check(mod)[1]:addon_utils.enable(mod,default_set=False)
assert addon_utils.check(mod)[1]
import bonsai.tool as tool
p=Path(bpy.data.filepath)
f=tool.Ifc.get()
assert f is not None,f
c=[o for o in f.by_type('IfcProduct') if o.Representation and not o.is_a('IfcDistributionPort')]
linked=[i for i in c if tool.Ifc.get_object(i) and tool.Ifc.get_entity(tool.Ifc.get_object(i))==i]
assert len(c)==len(linked)
assert tool.Ifc.get_path() in (p.with_suffix('.ifc').name,str(p.with_suffix('.ifc'))), tool.Ifc.get_path()
print('PORTABLE_OK',len(linked),tool.Ifc.get_path(),hashlib.sha256(p.with_suffix('.ifc').read_bytes()).hexdigest())
