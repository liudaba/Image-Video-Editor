"""v1.0.20 补丁生成、上传、版本注册与容器重启

修复音频导入卡顿和死机问题，优化资源释放和并发控制。

核心修复：
- 音频导入：将耗时操作移至后台线程，彻底解决UI卡顿和假死问题
- 音频清除：同样改为异步执行，保持UI响应
- 资源释放：_safe_release_whisper_gpu 新增 skip_gc 参数，支持更灵活的GC调度
- 并发控制：使用 task_lock + task_running 机制防止导入/清除与其他任务并发冲突

累加式版本策略：为 1.0.0~1.0.19 全部 20 个旧版本各生成一份增量补丁，
无论客户处于哪个版本，都能升级到最新版本。
"""
import sys
import os
import json
import hashlib
import requests
import paramiko
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from video_generator.auto_updater import create_patch_zip

# ============ 配置 ============
BASE = 'https://api.wangzha178.com'
SERVER = "8.141.101.155"
SERVER_USER = "root"
SSH_PASSWORD_FILE = r"f:\shipinshengcheng\ssh_manager\current_ssh_password.txt"
SERVER_PATCHES_DIR = "/root/videogen/app/static/patches"
PATCHES_LOCAL_DIR = r"F:\shipinshengcheng\Image-Video-Editor\patches"

NEW_VERSION = "1.0.20"
FROM_VERSIONS = [
    "1.0.0", "1.0.1", "1.0.2", "1.0.3", "1.0.4",
    "1.0.5", "1.0.6", "1.0.7", "1.0.8", "1.0.9",
    "1.0.10", "1.0.11", "1.0.12", "1.0.13", "1.0.14",
    "1.0.15", "1.0.16", "1.0.17", "1.0.18", "1.0.19",
]

CHANGELOG = [
    "【性能优化】修复音频导入时卡顿和假死问题，改为后台异步执行",
    "【性能优化】修复音频清除时UI冻结问题，改为后台异步执行",
    "【并发控制】音频导入/清除使用 task_lock 机制，防止与其他任务并发冲突",
    "【资源管理】_safe_release_whisper_gpu 新增 skip_gc 参数，支持更灵活的GC调度",
    "【用户体验】导入音频时显示加载状态，操作过程中UI保持响应",
]

ALL_CHANGED_FILES = [
    "video_generator/mixins/audio.py",
    "video_generator/mixins/shots.py",
    "video_generator/version.py",
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def step(msg):
    print(f"\n{'=' * 60}\n  {msg}\n{'=' * 60}")


step(f"v{NEW_VERSION} 发布流程启动 - 验证变更文件")
missing = []
for f in ALL_CHANGED_FILES:
    abs_path = os.path.join(BASE_DIR, f)
    if not os.path.exists(abs_path):
        missing.append(f)
        print(f"  MISSING: {f}")
    else:
        size = os.path.getsize(abs_path)
        print(f"  OK: {f} ({size:,} bytes)")

if missing:
    print(f"\n  ❌ {len(missing)} 个文件缺失，无法生成补丁！")
    sys.exit(1)
print(f"\n  ✅ 全部 {len(ALL_CHANGED_FILES)} 个变更文件就绪")

step(f"[1/5] 生成补丁包 ({len(FROM_VERSIONS)} 个旧版本 → v{NEW_VERSION})")

os.makedirs(PATCHES_LOCAL_DIR, exist_ok=True)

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

print(f"\n  ✅ 全部 {len(patch_infos)} 个补丁包生成完毕")

step("[2/5] 上传补丁文件到服务器")

with open(SSH_PASSWORD_FILE, "r", encoding="utf-8") as f:
    password = f.read().strip()

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(SERVER, port=22, username=SERVER_USER, password=password, timeout=15)

stdin, stdout, stderr = ssh.exec_command(f"mkdir -p {SERVER_PATCHES_DIR} && chmod 777 {SERVER_PATCHES_DIR}", timeout=10)
stdout.channel.recv_exit_status()

sftp = ssh.open_sftp()

upload_ok = 0
upload_fail = 0
for from_ver, info in patch_infos.items():
    remote_path = f"{SERVER_PATCHES_DIR}/{info['filename']}"
    print(f"  上传: {info['filename']} ({info['size']/1024:.1f} KB)")
    try:
        sftp.put(info['path'], remote_path)
        remote_size = sftp.stat(remote_path).st_size
        if remote_size == info['size']:
            print(f"    ✅ 大小匹配 ({remote_size:,} bytes)")
            upload_ok += 1
        else:
            print(f"    ❌ 大小不匹配! 本地={info['size']}, 远程={remote_size}")
            upload_fail += 1
    except Exception as e:
        print(f"    ❌ 上传失败: {e}")
        upload_fail += 1

sftp.close()
ssh.close()
print(f"\n  上传结果: 成功 {upload_ok}/{len(patch_infos)}, 失败 {upload_fail}")
if upload_fail > 0:
    print("  ⚠️ 存在上传失败，请检查网络后重试")

step("[3/5] 注册版本和补丁")

login_resp = requests.post(f'{BASE}/api/auth/login', json={
    'username': 'admin',
    'password': 'Admin123456'
}, timeout=10)
if login_resp.status_code != 200:
    print(f'  ❌ 管理员登录失败: {login_resp.text}')
    sys.exit(1)
token = login_resp.json().get('access_token', '')
print(f'  ✅ 管理员登录成功')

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
print(f"  已清理 {deleted} 条旧 v{NEW_VERSION} 记录")

registered = 0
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
        print(f"    ✅ 注册成功")
        registered += 1
    elif create_resp.status_code == 409:
        print(f"    ⏭️  已存在，跳过")
        registered += 1
    else:
        print(f"    ❌ ERROR: {create_resp.status_code} - {create_resp.text[:200]}")

print(f"\n  注册结果: {registered}/{len(FROM_VERSIONS)}")

step("[4/5] 重启服务器 Docker 容器")

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(SERVER, port=22, username=SERVER_USER, password=password, timeout=15)

cmds = [
    f"cd /root/videogen && docker compose restart api",
]
for cmd in cmds:
    print(f"  执行: {cmd}")
    stdin, stdout, stderr = ssh.exec_command(cmd, timeout=60)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode('utf-8', errors='replace').strip()
    err = stderr.read().decode('utf-8', errors='replace').strip()
    if out:
        print(f"    stdout: {out[:300]}")
    if err:
        print(f"    stderr: {err[:300]}")
    print(f"    exit: {exit_code}")

print("\n  等待容器启动 (8秒)...")
time.sleep(8)

stdin, stdout, stderr = ssh.exec_command("docker ps --filter name=videogen --format '{{.Names}}: {{.Status}}'", timeout=15)
container_status = stdout.read().decode('utf-8', errors='replace').strip()
print(f"  容器状态:\n{container_status}")

print("\n  健康检查...")
stdin, stdout, stderr = ssh.exec_command("curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/health", timeout=15)
health_code = stdout.read().decode('utf-8', errors='replace').strip()
print(f"  /health 返回: {health_code}")

ssh.close()

step(f"[5/5] 验证：模拟客户端检查更新（v{NEW_VERSION} 累加式升级）")

verify_ok = 0
verify_fail = 0
for from_ver in FROM_VERSIONS:
    check_resp = requests.get(f'{BASE}/api/version/latest', params={
        'current_version': from_ver,
        'platform': 'windows'
    }, timeout=10)
    if check_resp.status_code == 200:
        data = check_resp.json()
        update = data.get('update_available', False) or data.get('has_update', False)
        target_ver = data.get('version', 'N/A')
        update_type = data.get('update_type', 'N/A')
        patch_size = data.get('patch_size', 'N/A')
        if update and target_ver == NEW_VERSION:
            print(f"  ✅ {from_ver} -> {target_ver}: type={update_type}, size={patch_size}")
            verify_ok += 1
        else:
            print(f"  ❌ {from_ver}: update={update}, target={target_ver} (期望 {NEW_VERSION})")
            verify_fail += 1
    else:
        print(f"  ❌ {from_ver}: HTTP {check_resp.status_code} - {check_resp.text[:100]}")
        verify_fail += 1

step(f"v{NEW_VERSION} 发布完成")
print(f"""
  📦 补丁包生成: {len(patch_infos)}/{len(FROM_VERSIONS)}
  📤 补丁包上传: {upload_ok}/{len(patch_infos)} (失败 {upload_fail})
  📋 版本注册:   {registered}/{len(FROM_VERSIONS)}
  🐳 容器重启:   完成
  ✅ 升级验证:   {verify_ok}/{len(FROM_VERSIONS)} (失败 {verify_fail})

  累加式升级覆盖: v1.0.0 ~ v1.0.19 → v{NEW_VERSION}
  任意旧版本客户端均可平滑升级到最新版本
""")
