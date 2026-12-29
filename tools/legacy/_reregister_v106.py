"""重新注册v1.0.6补丁（先删除旧记录再重新创建）"""
import requests

BASE = 'https://api.wangzha178.com'
NEW_VERSION = "1.0.6"
FROM_VERSIONS = ["1.0.0", "1.0.1", "1.0.2", "1.0.3", "1.0.4", "1.0.5"]
CHANGELOG = [
    "修复垃圾桶窗口无法显示文件列表",
    "修复垃圾桶打开文件夹按钮打开错误目录",
    "修复日志时间与本地时间不同步",
    "修复输出视频文件名时间与本地时间不同步",
    "修复导入音频时缺少确认提示",
    "修复版本更新对话框不显示下载按钮",
    "修复GPU显存显示误报",
    "修复桌面快捷方式创建失败",
]

# 登录
login_resp = requests.post(f'{BASE}/api/auth/login', json={
    'username': 'admin', 'password': 'Admin123456'
}, timeout=10)
token = login_resp.json().get('access_token', '')
headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
print("登录成功")

# 获取所有版本
list_resp = requests.get(f'{BASE}/api/admin/versions', headers=headers, timeout=10)
versions = list_resp.json().get('versions', [])
print(f"当前版本记录数: {len(versions)}")

# 删除所有v1.0.6的记录
deleted = 0
for v in versions:
    if v.get('version') == NEW_VERSION:
        vid = v.get('id')
        del_resp = requests.delete(f'{BASE}/api/admin/versions/{vid}', headers=headers, timeout=10)
        if del_resp.status_code == 200:
            deleted += 1
            print(f"  删除: id={vid}, from={v.get('from_version')}")
        else:
            print(f"  删除失败: id={vid}, {del_resp.text[:100]}")
print(f"已删除 {deleted} 条v1.0.6记录")

# 重新注册
import json, zipfile, os
PATCHES_DIR = r"F:\shipinshengcheng\Image-Video-Editor\patches"

for from_ver in FROM_VERSIONS:
    patch_file = os.path.join(PATCHES_DIR, f"update_{from_ver}_to_{NEW_VERSION}.zip")
    size = os.path.getsize(patch_file)
    with zipfile.ZipFile(patch_file, 'r') as zf:
        manifest = json.loads(zf.read('manifest.json'))
        sha256 = manifest.get('sha256', '')
    
    version_data = {
        'version': NEW_VERSION,
        'update_type': 'patch',
        'from_version': from_ver,
        'patch_url': f'{BASE}/static/patches/update_{from_ver}_to_{NEW_VERSION}.zip',
        'patch_hash': sha256,
        'patch_size': size,
        'changelog': CHANGELOG,
        'priority': 'normal',
        'force_update': False,
    }
    
    create_resp = requests.post(f'{BASE}/api/admin/versions', json=version_data, headers=headers, timeout=10)
    if create_resp.status_code == 200:
        print(f"  注册: {from_ver} -> {NEW_VERSION} OK (sha256={sha256[:16]}...)")
    else:
        print(f"  注册失败: {from_ver} -> {NEW_VERSION}, {create_resp.text[:200]}")

# 验证
print("\n验证:")
for from_ver in FROM_VERSIONS:
    r = requests.get(f'{BASE}/api/version/latest', params={'current_version': from_ver, 'platform': 'windows'}, timeout=10)
    d = r.json()
    print(f"  {from_ver}: has_update={d.get('has_update')}, type={d.get('update_type')}, patch_size={d.get('patch_size')}, hash={d.get('patch_hash','')[:16]}...")

print("\n完成！")
