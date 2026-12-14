# 原生 Bonsai 测试重放

以包根目录为当前目录。确认 Blender 4.5.17 LTS 用户配置已启用 Bonsai 0.9.0-post1-py311。下面的操作只写新临时目录，不覆盖交付文件。可换成其他临时目录，但应保持同名 IFC / BLEND 配对。

```sh
B=blender
d="$(mktemp -d)"
script="$PWD/04-evidence/native/bonsai_layout.py"
src="$PWD/04-evidence/source/IFC-inputs"
for option in 4p-C01 4p 6p; do
  "$B" -b --offline-mode --disable-autoexec --python-exit-code 1 \
    -P "$script" -- save "$option" "$src" "$d"
  "$B" -b --offline-mode --disable-autoexec --python-exit-code 1 \
    -P "$script" -- open "$option" "$src" "$d"
done
"$B" -b "$d/176furnish-R105-4p-C01-Bonsai.blend" \
  --offline-mode --disable-autoexec --python-exit-code 1 \
  -P "$PWD/04-evidence/native/portable.py"
r="$(mktemp -d)"
cp "$d"/176furnish-R105-4p-C01-Bonsai.* "$r/"
"$B" -b "$r/176furnish-R105-4p-C01-Bonsai.blend" \
  --offline-mode --disable-autoexec --python-exit-code 1 \
  -P "$script" -- blend 4p-C01 "$src" "$d"
python3 04-evidence/native/check_schema.py "$d"
```

最后一步需 Python 环境中的 IfcOpenShell 0.9.0.post1（本次用 Bonsai 配套版本）。每次另存的 IFC 文件头可包含不同的时间戳，因此复核输入/输出 DATA 段与网格实体，而不是要求整个文件跨会话字节一致。Windows 用户可直接打开交付 IFC；示例是用于自动重放的 POSIX shell 命令。
