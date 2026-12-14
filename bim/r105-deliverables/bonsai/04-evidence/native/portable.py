"""Prepare a fully portable C01 study view. Run only on the generated view."""
import bpy, sys, json, hashlib
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
view=Path(bpy.data.filepath)
assert __debug__ and view.name=="176furnish-R105-4p-C01-Bonsai.blend"
report=view.parent/'evidence'/'176furnish-R105-4p-C01-save.json'
record=json.loads(report.read_text())
assert sha(view)==record["blend_sha256"]
assert sha(view.with_suffix(".ifc"))==record["ifc_sha256"]
assert not bpy.data.texts and not bpy.data.libraries
# Remove unused startup brushes, material references and default path from the
# Shading workspace's file browser before sharing a portable model.
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
for screen in bpy.data.screens:
    for a in screen.areas:
        for s in a.spaces:
            if s.type=='FILE_BROWSER' and s.params:
                s.params.directory=b'/'*len(s.params.directory)
                s.params.directory=b'//'
assert not bpy.utils.blend_paths()
assert len(bpy.data.objects)==180
assert sum(o.type=='MESH' and o.visible_get() for o in bpy.data.objects)==150
bpy.context.preferences.filepaths.save_version=0
assert bpy.ops.wm.save_as_mainfile(filepath=str(view),compress=True,relative_remap=False)=={"FINISHED"}
assert sha(view.with_suffix(".ifc"))==record["ifc_sha256"]
record["initial_blend_sha256"]=record["blend_sha256"]
record["blend_sha256"]=sha(view)
record["portable_view"]="Removed unused Blender startup datablocks and reset default file browser location."
report.write_text(json.dumps(record,indent=2,ensure_ascii=False)+'\n')
print("PORTABLE_VIEW",record["blend_sha256"])
