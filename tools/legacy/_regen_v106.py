"""重新生成v1.0.6补丁（包含_open_trash_folder修复）"""
import sys
import os
import json
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from video_generator.auto_updater import create_patch_zip

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PATCHES_DIR = os.path.join(BASE_DIR, 'patches')
os.makedirs(PATCHES_DIR, exist_ok=True)

ALL_CHANGED_FILES = [
    "video_generator/auto_updater.py",
    "video_generator/mixins/images.py",
    "video_generator/mixins/resource.py",
    "video_generator/app.py",
    "video_generator/mixins/logging.py",
    "video_generator/mixins/ui_handlers.py",
    "video_generator/mixins/video.py",
    "video_generator/mixins/audio.py",
    "video_generator/version.py",
    "CreateShortcut.bat",
    "CreateShortcut.ps1",
]

new_version = "1.0.6"
release_notes = (
    "修复垃圾桶窗口无法显示文件列表\n"
    "修复垃圾桶打开文件夹按钮打开错误目录\n"
    "修复日志时间与本地时间不同步\n"
    "修复输出视频文件名时间与本地时间不同步\n"
    "修复导入音频时缺少确认提示\n"
    "修复版本更新对话框不显示下载按钮\n"
    "修复GPU显存显示误报\n"
    "修复桌面快捷方式创建失败"
)

from_versions = ["1.0.0", "1.0.1", "1.0.2", "1.0.3", "1.0.4", "1.0.5"]

print("重新生成 v1.0.6 补丁包...")
results = []
for from_ver in from_versions:
    output_path = os.path.join(PATCHES_DIR, f"update_{from_ver}_to_{new_version}.zip")
    if os.path.exists(output_path):
        os.remove(output_path)
    print(f"  生成: {from_ver} -> {new_version}")
    result = create_patch_zip(
        version=new_version,
        from_version=from_ver,
        changed_files=ALL_CHANGED_FILES,
        output_path=output_path,
        release_notes=release_notes,
        force_update=False,
        base_dir=BASE_DIR,
    )
    print(f"    SHA256: {result['sha256']}, 大小: {result['size']/1024:.1f} KB, 文件数: {result['file_count']}")
    results.append({"from_version": from_ver, "path": result['path'], "sha256": result['sha256'], "size": result['size']})

# 验证
print("\n验证补丁包...")
for r in results:
    with zipfile.ZipFile(r['path'], 'r') as zf:
        manifest = json.loads(zf.read('manifest.json'))
        files = [f['path'] for f in manifest.get('files', [])]
        missing = [f for f in ALL_CHANGED_FILES if f not in files]
        if missing:
            print(f"  {r['from_version']}: MISSING {missing}")
        else:
            print(f"  {r['from_version']}: OK ({len(files)} files)")

print("\n补丁包重新生成完成！")
