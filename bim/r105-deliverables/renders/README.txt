176furnish R10.5 | Blender renders
Source: https://github.com/zhixuanlyu-beep/176furnish/tree/0a638af75f3dd527d659c534821ae9c0cdad01f0
Blender 5.2.1 LTS | Cycles CPU | 2400 x 1866 px | 128 samples (maximum) | denoised
Original repository model, lighting and camera positions; no design geometry altered.
Frame 1, doors closed and four-seat configuration. Ceilings hidden for 01 and 02 only.
Three-dimensional concept views, not construction documents.

01_Axonometric    全屋轴测
02_Top            全屋俯视
03_Living_to_C    客厅朝 C 区
04_C_to_Living    C 区朝客厅
05_Coffee         咖啡区
06_Dining_Kitchen 餐厨
07_Study          书房

Reproduce from the source checkout (Blender 5.2.1 LTS):
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/render_3d.py -- --device CPU
