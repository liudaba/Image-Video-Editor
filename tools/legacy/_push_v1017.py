"""v1.0.17 补丁生成、上传与版本注册

修复Whisper语音识别显存泄漏及资源释放逻辑漏洞：
- 实现_safe_release_whisper_gpu统一释放方法，修复5处调用未定义的致命bug
- 修复CUDA不可用时模型永远不释放的CPU内存泄漏
- 修复transcribe()硬编码fp16=False导致GPU显存浪费50%
- 修复模型释放时缺少torch.cuda.synchronize()导致显存释放不彻底
- 修复model.to("cpu")再del导致CPU额外分配3GB权重副本
- 修复on_close退出时未释放Whisper/Ollama/GPU资源
- 修复import_audio中释放状态判断逻辑错误
- 修复video.py和audio.py中重复释放whisper模型
- 修复_whisper_model_size未清理导致模型大小判断错误
- 修正audio.py中MRO覆盖顺序的误导性注释
"""
import sys
import os
import json
import zipfile
import requests
import paramiko
import hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from video_generator.auto_updater import create_patch_zip

BASE = 'https://api.wangzha178.com'
SERVER = "8.141.101.155"
SERVER_USER = "root"
SSH_PASSWORD_FILE = r"f:\shipinshengcheng\ssh_manager\current_ssh_password.txt"
SERVER_PATCHES_DIR = "/root/videogen/app/static/patches"
PATCHES_LOCAL_DIR = r"F:\shipinshengcheng\Image-Video-Editor\patches"

NEW_VERSION = "1.0.17"
FROM_VERSIONS = ["1.0.0", "1.0.1", "1.0.2", "1.0.3", "1.0.4", "1.0.5", "1.0.6", "1.0.7", "1.0.8", "1.0.9", "1.0.10", "1.0.11", "1.0.12", "1.0.13", "1.0.14", "1.0.15", "1.0.16"]
CHANGELOG = [
    "修复Whisper语音识别显存持续上涨的严重泄漏问题",
    "实现统一的GPU显存安全释放方法(synchronize+del+gc+empty_cache)",
    "修复无GPU环境下Whisper模型CPU内存永远不释放的bug",
    "修复语音识别在GPU上使用FP32导致显存浪费50%的问题",
    "修复程序退出时未释放Whisper/Ollama/GPU资源",
    "修复模型释放时缺少CUDA同步导致显存释放不彻底",
    "修复重复释放Whisper模型导致的潜在崩溃",
    "修复模型大小变更后判断错误导致跳过重新加载",
]

ALL_CHANGED_FILES = [
    "video_generator/mixins/audio.py",
    "video_generator/mixins/shots.py",
    "video_generator/mixins/ui_handlers.py",
    "video_generator/mixins/video.py",
    "video_generator/optimization.py",
    "video_generator/version.py",
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

print("=" * 60)
print(f"  v{NEW_VERSION} 补丁生成、上传与版本注册")
print("=" * 60)

# ========== 第一步：生成补丁包 ==========
print(f"\n[1/4] 生成补丁包 ({len(FROM_VERSIONS)} 个旧版本)...")

patch_infos = {}
for from_ver in FROM_VERSIONS:
    output_path = os.path.join(PATCHES_LOCAL_DIR, f"update_{from_ver}_to_{NEW_VERSION}.zip")
    if os.path.exists(output_path):
        os.remove(output_path)
    print(f"  生成: {from_ver} -> {NEW_VERSION}")
    result = create_patch_zip(
        version=NEW_VERSION,
        from_version=from_ver,
        changed_files=ALL_CHANGED_FILES,
        output_path=output_path,
        release_notes="\n".join(CHANGELOG),
        force_update=False,
        base_dir=BASE_DIR,
    )
    print(f"    SHA256: {result['sha256'][:16]}..., 大小: {result['size']/1024:.1f} KB, 文件数: {result['file_count']}")
    patch_infos[from_ver] = {
        'path': result['path'],
        'size': result['size'],
        'sha256': result['sha256'],
        'filename': os.path.basename(result['path']),
    }

# ========== 第二步：上传补丁到服务器 ==========
print(f"\n[2/4] 上传补丁文件到服务器...")

with open(SSH_PASSWORD_FILE, "r", encoding="utf-8") as f:
    password = f.read().strip()

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(SERVER, port=22, username=SERVER_USER, password=password, timeout=15)

stdin, stdout, stderr = ssh.exec_command(f"mkdir -p {SERVER_PATCHES_DIR} && chmod 777 {SERVER_PATCHES_DIR}", timeout=10)
stdout.channel.recv_exit_status()

sftp = ssh.open_sftp()

for from_ver, info in patch_infos.items():
    remote_path = f"{SERVER_PATCHES_DIR}/{info['filename']}"
    print(f"  上传: {info['filename']} ({info['size']/1024:.1f} KB)")
    sftp.put(info['path'], remote_path)
    remote_size = sftp.stat(remote_path).st_size
    if remote_size == info['size']:
        print(f"    OK: 大小匹配 ({remote_size} bytes)")
    else:
        print(f"    ERROR: 大小不匹配! 本地={info['size']}, 远程={remote_size}")

sftp.close()
ssh.close()

# ========== 第三步：管理员登录 + 清理旧版本记录 ==========
print("\n[3/4] 注册版本和补丁...")

login_resp = requests.post(f'{BASE}/api/auth/login', json={
    'username': 'admin',
    'password': 'Admin123456'
}, timeout=10)
if login_resp.status_code != 200:
    print(f'  登录失败: {login_resp.text}')
    sys.exit(1)
token = login_resp.json().get('access_token', '')
print(f'  管理员登录成功')

headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

list_resp = requests.get(f'{BASE}/api/admin/versions', headers=headers, timeout=10)
versions = list_resp.json().get('versions', [])
deleted = 0
for v in versions:
    if v.get('version') == NEW_VERSION:
        vid = v.get('id')
        del_resp = requests.delete(f'{BASE}/api/admin/versions/{vid}', headers=headers, timeout=10)
        if del_resp.status_code == 200:
            deleted += 1
            print(f"  删除旧记录: id={vid}, from={v.get('from_version')}")
print(f"  已删除 {deleted} 条旧v{NEW_VERSION}记录")

# ========== 第四步：注册版本和补丁 ==========
for from_ver in FROM_VERSIONS:
    info = patch_infos[from_ver]

    version_data = {
        'version': NEW_VERSION,
        'update_type': 'patch',
        'from_version': from_ver,
        'patch_url': f'{BASE}/static/patches/{info["filename"]}',
        'patch_hash': info['sha256'],
        'patch_size': info['size'],
        'changelog': CHANGELOG,
        'priority': 'normal',
        'force_update': False,
    }

    print(f"  注册: {from_ver} -> {NEW_VERSION}")
    create_resp = requests.post(f'{BASE}/api/admin/versions', json=version_data, headers=headers, timeout=10)
    if create_resp.status_code == 200:
        print(f"    OK: 注册成功")
    elif create_resp.status_code == 409:
        print(f"    SKIP: 已存在")
    else:
        print(f"    ERROR: {create_resp.status_code} - {create_resp.text[:200]}")

# ========== 验证 ==========
print("\n" + "=" * 60)
print("  验证：模拟客户端检查更新")
print("=" * 60)
for from_ver in FROM_VERSIONS:
    check_resp = requests.get(f'{BASE}/api/version/latest', params={
        'current_version': from_ver,
        'platform': 'windows'
    }, timeout=10)
    if check_resp.status_code == 200:
        data = check_resp.json()
        update = data.get('update_available', False) or data.get('has_update', False)
        patch_url = data.get('patch_url', 'N/A')
        update_type = data.get('update_type', 'N/A')
        patch_size = data.get('patch_size', 'N/A')
        patch_hash = data.get('patch_hash', 'N/A')
        print(f"  {from_ver}: update={update}, type={update_type}, size={patch_size}, hash={str(patch_hash)[:16]}...")
    else:
        print(f"  {from_ver}: ERROR {check_resp.status_code} - {check_resp.text[:100]}")

print("\n" + "=" * 60)
print(f"  v{NEW_VERSION} 部署完成！")
print("=" * 60)
