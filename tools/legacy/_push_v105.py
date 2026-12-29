"""上传v1.0.5补丁到服务器并注册版本（累加式更新）"""
import requests
import paramiko
import os
import json

BASE = 'https://api.wangzha178.com'
SERVER = "8.141.101.155"
SERVER_USER = "root"
SSH_PASSWORD_FILE = r"f:\shipinshengcheng\ssh_manager\current_ssh_password.txt"
SERVER_PATCHES_DIR = "/root/videogen/app/static/patches"
PATCHES_LOCAL_DIR = r"F:\shipinshengcheng\Image-Video-Editor\patches"

# 补丁信息
NEW_VERSION = "1.0.5"
FROM_VERSIONS = ["1.0.0", "1.0.1", "1.0.2", "1.0.3", "1.0.4"]
CHANGELOG = [
    "修复垃圾桶窗口无法显示文件列表（TclError崩溃）",
    "修复垃圾桶文件夹名统一为output_project格式",
    "修复日志时间与本地时间不同步（UTC改为本地时间）",
    "修复版本更新对话框不显示下载按钮",
    "修复GPU显存显示误报",
    "修复桌面快捷方式创建失败",
]

# 读取补丁包的sha256和size
def get_patch_info(from_ver):
    patch_file = os.path.join(PATCHES_LOCAL_DIR, f"update_{from_ver}_to_{NEW_VERSION}.zip")
    if not os.path.exists(patch_file):
        print(f"  ERROR: 补丁文件不存在: {patch_file}")
        return None
    size = os.path.getsize(patch_file)
    # 读取sha256从文件名对应的manifest
    import zipfile
    with zipfile.ZipFile(patch_file, 'r') as zf:
        manifest = json.loads(zf.read('manifest.json'))
        sha256 = manifest.get('sha256', '')
    return {
        'path': patch_file,
        'size': size,
        'sha256': sha256,
        'filename': os.path.basename(patch_file),
    }

# 1. SSH上传补丁文件
print("=" * 60)
print("  v1.0.5 补丁上传与版本注册")
print("=" * 60)

print("\n[1/3] 上传补丁文件到服务器...")
with open(SSH_PASSWORD_FILE, "r", encoding="utf-8") as f:
    password = f.read().strip()

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(SERVER, port=22, username=SERVER_USER, password=password, timeout=15)

# 确保目录存在
stdin, stdout, stderr = ssh.exec_command(f"mkdir -p {SERVER_PATCHES_DIR} && chmod 777 {SERVER_PATCHES_DIR}", timeout=10)
stdout.channel.recv_exit_status()

sftp = ssh.open_sftp()

for from_ver in FROM_VERSIONS:
    info = get_patch_info(from_ver)
    if not info:
        continue
    remote_path = f"{SERVER_PATCHES_DIR}/{info['filename']}"
    print(f"  上传: {info['filename']} ({info['size']/1024:.1f} KB)")
    sftp.put(info['path'], remote_path)
    # 验证
    remote_size = sftp.stat(remote_path).st_size
    if remote_size == info['size']:
        print(f"    OK: 大小匹配 ({remote_size} bytes)")
    else:
        print(f"    ERROR: 大小不匹配! 本地={info['size']}, 远程={remote_size}")

sftp.close()

# 验证容器内可见
print("\n  验证容器内文件...")
stdin, stdout, stderr = ssh.exec_command(f"docker exec videogen-api-1 ls -la /app/app/static/patches/ 2>&1", timeout=10)
print(f"  {stdout.read().decode().strip()}")

ssh.close()

# 2. 管理员登录
print("\n[2/3] 管理员登录...")
login_resp = requests.post(f'{BASE}/api/auth/login', json={
    'username': 'admin',
    'password': 'Admin123456'
}, timeout=10)
if login_resp.status_code != 200:
    print(f'  登录失败: {login_resp.text}')
    exit(1)
token = login_resp.json().get('access_token', '')
print(f'  登录成功')

headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

# 3. 检查版本是否已存在
print("\n[3/3] 注册版本和补丁...")
list_resp = requests.get(f'{BASE}/api/admin/versions', headers=headers, timeout=10)
existing_versions = []
if list_resp.status_code == 200:
    existing_versions = [v['version'] for v in list_resp.json().get('versions', [])]

if NEW_VERSION in existing_versions:
    print(f"  版本 {NEW_VERSION} 已存在，跳过创建")
else:
    # 为每个 from_version 注册补丁
    for from_ver in FROM_VERSIONS:
        info = get_patch_info(from_ver)
        if not info:
            continue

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

# 验证：模拟客户端检查更新
print("\n" + "=" * 60)
print("  验证：模拟客户端检查更新")
print("=" * 60)
for from_ver in FROM_VERSIONS:
    check_resp = requests.get(f'{BASE}/api/version/check', params={
        'current_version': from_ver,
        'platform': 'windows'
    }, timeout=10)
    if check_resp.status_code == 200:
        data = check_resp.json()
        update = data.get('update_available', False)
        patch_url = data.get('patch_url', 'N/A')
        update_type = data.get('update_type', 'N/A')
        print(f"  {from_ver}: update={update}, type={update_type}, patch_url={patch_url[:80] if patch_url and patch_url != 'N/A' else 'N/A'}")
    else:
        print(f"  {from_ver}: ERROR {check_resp.status_code} - {check_resp.text[:100]}")

print("\n" + "=" * 60)
print("  v1.0.5 部署完成！")
print("=" * 60)
