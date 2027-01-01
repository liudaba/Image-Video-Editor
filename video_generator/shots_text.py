# -*- coding: utf-8 -*-
"""分镜文本处理常量与纯函数（繁简转换、ASR 纠错、提示词正则）"""
from video_generator.diagnostics import log_swallowed
import re

# P2.1: 预编译热点正则（避免高频文本处理中重复查缓存）
_RE_HOT_001 = re.compile('[^\\u4e00-\\u9fff\\w]')
_RE_HOT_002 = re.compile('[\\u4e00-\\u9fff]+')
_RE_HOT_003 = re.compile(',\\s*,')
_RE_HOT_004 = re.compile('^\\s*,|,\\s*$')
_RE_HOT_005 = re.compile('[\\u4e00-\\u9fff]')
_RE_HOT_006 = re.compile('\\(\\s*:\\s*[\\d.]+\\s*\\)')
_RE_HOT_007 = re.compile('\\(\\s*\\)')
_RE_HOT_008 = re.compile('[，]')
_RE_HOT_009 = re.compile('  +')
_RE_HOT_010 = re.compile('\\s+,')
_RE_HOT_011 = re.compile('<unused\\d+>')
_RE_HOT_012 = re.compile(',\\s*\\.\\s*')
_RE_HOT_013 = re.compile('\\.\\s*(?=,|$)')
_RE_HOT_014 = re.compile(r'^[，,。、：:；;\s]+')
_RE_HOT_015 = re.compile(r'[，,。、：:；;\s]+$')
_RE_HOT_016 = re.compile('\\(\\s*,\\s*\\)')
_RE_HOT_017 = re.compile(",?\\s*'s\\s+")
_RE_HOT_018 = re.compile('\\bbetween\\s+and\\b', re.IGNORECASE)
_RE_HOT_019 = re.compile('\\bof\\s+on\\b', re.IGNORECASE)
_RE_HOT_020 = re.compile('\\bwith\\s+and\\b', re.IGNORECASE)
_RE_HOT_021 = re.compile('\\bfrom\\s+to\\b', re.IGNORECASE)
_RE_HOT_022 = re.compile('\\band\\s*,', re.IGNORECASE)
_RE_HOT_023 = re.compile(',\\s*\\band\\s+', re.IGNORECASE)
_RE_HOT_024 = re.compile('(^|[\\s,(])-\\w{2,}')
_RE_HOT_025 = re.compile('\\b\\w*ousne\\b')
_RE_HOT_026 = re.compile('\\b\\w*icne\\b')
_RE_HOT_027 = re.compile('\\b\\w*fulne\\b')
_RE_HOT_028 = re.compile('\\b\\w*lessne\\b')
_RE_HOT_029 = re.compile('\\bemphas\\b', re.IGNORECASE)
_RE_HOT_030 = re.compile('\\b\\w*ominou\\b', re.IGNORECASE)
_RE_HOT_031 = re.compile('\\b\\w*debri\\b', re.IGNORECASE)
_RE_HOT_032 = re.compile('\\bof\\s+and\\b', re.IGNORECASE)
_RE_HOT_033 = re.compile('\\bof\\s+(\\w+ing)\\b', re.IGNORECASE)
_RE_HOT_034 = re.compile('\\b(?:of|in|at|on|for|to|from|by|with)\\s*,', re.IGNORECASE)
_RE_HOT_035 = re.compile('\\]\\s*\\|\\s*')
_RE_HOT_036 = re.compile(',\\s*,+')
_RE_HOT_037 = re.compile('^\\s*,\\s*')
_RE_HOT_038 = re.compile('\\s*,\\s*$')
_RE_HOT_039 = re.compile('\\s{2,}')
_RE_HOT_040 = re.compile('\\([^)]*:[\\d.]+\\)')
_RE_HOT_041 = re.compile('\\[([^]]*):[\\d.]+\\]')
_RE_HOT_042 = re.compile('\\(\\(([^)]+)\\)\\)')
_RE_HOT_043 = re.compile('\\(\\s+([a-zA-Z][a-zA-Z\\s]*?)\\s*:\\s*([\\d.]+)\\s*\\)')
_RE_HOT_044 = re.compile('\\s*,\\s*,\\s*')
_RE_HOT_045 = re.compile(',?\\s*\\(?\\s*documentary style\\s*\\)?\\s*,?', re.IGNORECASE)
_RE_HOT_046 = re.compile('[，、,的与和及]')
_RE_HOT_047 = re.compile('.*?[:：]\\s*')
_RE_HOT_048 = re.compile('^[\\u4e00-\\u9fff]+$')
_RE_HOT_049 = re.compile('(\\w+ized)')
_RE_HOT_050 = re.compile('(\\w+ized)\\s+(\\w+)')
_RE_HOT_051 = re.compile('\\b\\w+ized\\b')
_RE_HOT_052 = re.compile('\\[|\\]')
_RE_HOT_053 = re.compile('\\([^)]*:\\s*1\\.\\d+\\)')

_SIMPLIFIED_TO_TRADITIONAL = {
    '达': '達', '尔': '爾', '灵': '靈', '长': '長', '类': '類', '论': '論',
    '进': '進', '劳': '勞', '动': '動', '职': '職', '场': '場', '数': '數',
    '万': '萬', '亿': '億', '审': '審', '与': '與', '专': '專', '业': '業',
    '丛': '叢', '东': '東', '丝': '絲', '两': '兩', '严': '嚴', '丧': '喪',
    '争': '爭', '丰': '豐', '临': '臨', '为': '為', '丽': '麗', '举': '舉',
    '么': '麼', '义': '義', '乌': '烏', '乐': '樂', '乔': '喬', '习': '習',
    '乡': '鄉', '书': '書', '买': '買', '乱': '亂', '于': '於', '产': '產',
    '亲': '親', '仅': '僅', '从': '從', '众': '眾', '仑': '侖', '仓': '倉',
    '仪': '儀', '们': '們', '价': '價', '优': '優', '伙': '夥', '会': '會',
    '伟': '偉', '传': '傳', '伤': '傷', '伦': '倫', '伪': '偽', '余': '餘',
    '侠': '俠', '侦': '偵', '侧': '側', '侨': '僑', '俭': '儉', '侣': '侶',
    '储': '儲', '党': '黨', '兰': '蘭', '关': '關', '兴': '興', '养': '養',
    '兽': '獸', '内': '內', '册': '冊', '写': '寫', '军': '軍', '农': '農',
    '决': '決', '况': '況', '冲': '衝', '净': '淨', '凉': '涼', '减': '減',
    '几': '幾', '凭': '憑', '凯': '凱', '划': '劃', '刘': '劉', '则': '則',
    '刚': '剛', '创': '創', '删': '刪', '别': '別', '剑': '劍', '剧': '劇',
    '办': '辦', '务': '務', '劲': '勁', '势': '勢', '勋': '勳', '胜': '勝',
    '励': '勵', '劝': '勸', '汇': '匯', '区': '區', '协': '協', '却': '卻',
    '厅': '廳', '历': '歷', '厉': '厲', '压': '壓', '厌': '厭', '参': '參',
    '变': '變', '叠': '疊', '号': '號', '国': '國', '图': '圖', '圆': '圓',
    '圣': '聖', '坚': '堅', '坛': '壇', '墙': '牆', '奖': '獎', '妇': '婦',
    '妈': '媽', '婴': '嬰', '孙': '孫', '学': '學', '宁': '寧', '宝': '寶',
    '实': '實', '宽': '寬', '宾': '賓', '导': '導', '将': '將', '层': '層',
    '属': '屬', '岛': '島', '岁': '歲', '师': '師', '带': '帶', '帮': '幫',
    '广': '廣', '庆': '慶', '废': '廢', '库': '庫', '应': '應', '开': '開',
    '异': '異', '弃': '棄', '张': '張', '弹': '彈', '强': '強', '归': '歸',
    '当': '當', '忆': '憶', '态': '態', '愤': '憤', '戏': '戲', '战': '戰',
    '户': '戶', '执': '執', '扩': '擴', '扫': '掃', '扬': '揚', '扰': '擾',
    '担': '擔', '据': '據', '拥': '擁', '击': '擊', '挡': '擋', '挤': '擠',
    '挥': '揮', '摄': '攝', '摆': '擺', '摇': '搖', '摊': '攤', '敌': '敵',
    '斗': '鬥', '无': '無', '旧': '舊', '时': '時', '显': '顯', '暂': '暫',
    '术': '術', '机': '機', '杀': '殺', '权': '權', '条': '條', '来': '來',
    '杨': '楊', '极': '極', '枪': '槍', '柜': '櫃', '栋': '棟', '标': '標',
    '检': '檢', '楼': '樓', '横': '橫', '桥': '橋', '欢': '歡', '残': '殘',
    '气': '氣', '汉': '漢', '汤': '湯', '泽': '澤', '洁': '潔', '测': '測',
    '浓': '濃', '涛': '濤', '润': '潤', '涨': '漲', '温': '溫', '滨': '濱',
    '滩': '灘', '潜': '潛', '灭': '滅', '灯': '燈', '灾': '災', '炉': '爐',
    '点': '點', '烂': '爛', '炼': '煉', '热': '熱', '烧': '燒', '营': '營',
    '蓝': '藍', '质': '質', '赞': '贊', '跃': '躍', '践': '踐', '车': '車',
    '轨': '軌', '转': '轉', '轮': '輪', '软': '軟', '轰': '轟', '载': '載',
    '辅': '輔', '辆': '輛', '辉': '輝', '输': '輸', '辞': '辭', '边': '邊',
    '迁': '遷', '过': '過', '迈': '邁', '运': '運', '还': '還', '这': '這',
    '远': '遠', '违': '違', '连': '連', '迟': '遲', '选': '選', '递': '遞',
    '遗': '遺', '遥': '遙', '酿': '釀', '释': '釋', '针': '針', '钟': '鐘',
    '钢': '鋼', '铁': '鐵', '银': '銀', '链': '鏈', '销': '銷', '锁': '鎖',
    '锋': '鋒', '错': '錯', '录': '錄', '锦': '錦', '键': '鍵', '镇': '鎮',
    '门': '門', '闭': '閉', '间': '間', '闹': '鬧', '闻': '聞', '阔': '闊',
    '阳': '陽', '阴': '陰', '阵': '陣', '阶': '階', '际': '際', '陆': '陸',
    '陈': '陳', '险': '險', '隐': '隱', '难': '難', '双': '雙', '离': '離',
    '云': '雲', '电': '電', '雾': '霧', '静': '靜', '韦': '韋', '韧': '韌',
    '韩': '韓', '韵': '韻', '响': '響', '页': '頁', '顺': '順', '须': '須',
    '预': '預', '领': '領', '头': '頭', '频': '頻', '题': '題', '颜': '顏',
    '额': '額', '风': '風', '飘': '飄', '飞': '飛', '饭': '飯', '饮': '飲',
    '饰': '飾', '饱': '飽', '马': '馬', '驱': '驅', '驴': '驢', '驶': '駛',
    '驻': '駐', '驾': '駕', '骂': '罵', '骄': '驕', '验': '驗', '骑': '騎',
    '骗': '騙', '腾': '騰', '鱼': '魚', '鲜': '鮮', '鲸': '鯨', '鸟': '鳥',
    '鸡': '雞', '鸣': '鳴', '鸥': '鷗', '鸭': '鴨', '鹅': '鵝', '鹤': '鶴',
    '齐': '齊', '齿': '齒', '龙': '龍', '龟': '龜', '罗': '羅', '里': '裡',
    '纸': '紙', '杆': '桿', '稳': '穩', '矿': '礦', '脑': '腦', '给': '給',
    '装': '裝', '亚': '亞', '个': '個', '织': '織', '样': '樣', '觉': '覺',
    '维': '維', '现': '現', '状': '狀', '贵': '貴', '线': '線', '轻': '輕',
    '说': '說', '卖': '賣', '顾': '顧', '简': '簡', '华': '華', '顿': '頓',
    '债': '債', '邻': '鄰', '虽': '雖', '总': '總', '让': '讓', '处': '處',
    '种': '種', '御': '禦', '后': '後', '经': '經', '顶': '頂', '济': '濟',
    '盘': '盤', '许': '許', '赎': '贖', '赌': '賭', '筹': '籌', '码': '碼',
    '纽': '紐', '彻': '徹', '损': '損', '衬': '襯', '贴': '貼', '购': '購',
    '贷': '貸', '贸': '貿', '费': '費', '贺': '賀', '贼': '賊', '赔': '賠',
    '赚': '賺', '赛': '賽', '赶': '趕', '趋': '趨', '踪': '蹤', '轧': '軋',
    '轴': '軸', '较': '較', '辈': '輩', '辊': '輥', '辍': '輟', '辑': '輯',
    '辔': '轡', '辕': '轅', '辖': '轄', '邓': '鄧', '邮': '郵', '郑': '鄭',
    '钓': '釣', '铃': '鈴', '铅': '鉛', '铢': '銖', '铭': '銘', '铺': '鋪',
    '锏': '鐧', '闲': '閒', '闷': '悶', '闸': '閘', '阁': '閣', '阀': '閥',
    '阕': '闋', '阑': '闌', '阒': '闃', '阖': '闔', '阙': '闕', '陕': '陝',
    '隶': '隸', '雇': '僱', '雏': '雛', '麦': '麥', '麸': '麩', '麹': '麴',
    '黄': '黃', '龄': '齡', '龀': '齔', '龁': '齕', '龃': '齟', '龅': '齙',
    '龆': '齠', '龇': '齜', '龈': '齦', '龉': '齬', '龊': '齪', '龋': '齲',
    '龌': '齷', '龚': '龔', '龛': '龕', '游': '遊', '干': '幹', '系': '係',
    '发': '發', '复': '復', '制': '製', '板': '闆', '表': '錶', '困': '睏',
    '厂': '廠', '范': '範', '台': '臺', '准': '準', '确': '確', '朴': '樸',
    '筑': '築', '蜡': '蠟', '松': '鬆', '舍': '捨', '咸': '鹹', '岩': '巖',
    '谷': '穀', '征': '徵', '致': '緻', '出': '齣', '沈': '瀋', '拓': '搨',
    '挽': '輓', '搓': '撚', '拟': '擬', '毁': '毀', '涂': '塗', '泼': '潑',
}

# 补充 _SIMPLIFIED_TO_TRADITIONAL 中遗漏的常见繁简映射
_SIMPLIFIED_TO_TRADITIONAL.update({
    '对': '對', '单': '單', '忧': '憂', '舱': '艙', '钉': '釘',
    '冲': '沖', '择': '擇', '问': '問',
    '适': '適', '续': '續',
    '绕': '繞', '纲': '綱', '网': '網',
    '罚': '罰', '罢': '罷',
    '趋': '趨', '赶': '趕',
    '辩': '辯',
    '凑': '湊',
})

_TRADITIONAL_TO_SIMPLIFIED = {v: k for k, v in _SIMPLIFIED_TO_TRADITIONAL.items() if k != v}

# 尝试使用opencc进行更完整的繁简转换
_opencc_converter = None
_opencc_available = False
try:
    import opencc
    _opencc_converter = opencc.OpenCC('t2s')
    _opencc_available = True
except (ImportError, Exception):
    _opencc_available = False

def _ensure_simplified_chinese(text):
    """将繁体中文转换为简体中文
    
    优先使用opencc库（覆盖完整、准确），回退到手动映射字典。
    """
    if not text:
        return text
    if _opencc_available and _opencc_converter:
        try:
            return _opencc_converter.convert(text)
        except Exception as _diag_exc:
            log_swallowed("shots:_ensure_simplified_chinese", _diag_exc, "warning")
    return ''.join(_TRADITIONAL_TO_SIMPLIFIED.get(c, c) for c in text)

_TRANSLATION_MAPPING = {
    '人': 'person', '男人': 'man', '女人': 'woman', '老人': 'elderly person',
    '小孩': 'child', '年轻人': 'young person', '学生': 'student', '医生': 'doctor',
    '护士': 'nurse', '警察': 'police officer', '军人': 'soldier', '教师': 'teacher',
    '记者': 'journalist', '商人': 'businessman', '科学家': 'scientist',
    '工程师': 'engineer', '运动员': 'athlete', '演员': 'actor',
    '总统': 'president', '总理': 'prime minister', '部长': 'minister',
    '司令': 'commander', '长官': 'officer', '領導人': 'leader',
    '人群': 'crowd', '群众': 'people', '群眾': 'people',
    '總統': 'president', '總理': 'prime minister', '部長': 'minister',
    '長官': 'officer',
    '年輕人': 'young person', '學生': 'student', '醫生': 'doctor',
    '護士': 'nurse', '軍人': 'soldier', '教師': 'teacher',
    '科學家': 'scientist', '工程師': 'engineer', '運動員': 'athlete',
    '演員': 'actor', '歌手': 'singer',
    '城市': 'city', '城镇': 'town', '农村': 'countryside', '乡村': 'village',
    '街道': 'street', '道路': 'road', '商场': 'shopping mall', '餐厅': 'restaurant',
    '医院': 'hospital', '学校': 'school', '工厂': 'factory', '办公室': 'office',
    '图书馆': 'library', '公园': 'park', '山': 'mountain',
 '湖': 'lake', '海': 'sea', '森林': 'forest',
 '沙漠': 'desert', '房间': 'room', '楼': 'building',
    '机场': 'airport', '车站': 'station', '码头': 'dock',
    '城鎮': 'town', '農村': 'countryside', '鄉村': 'village',
    '商場': 'shopping mall', '餐廳': 'restaurant',
    '醫院': 'hospital', '學校': 'school', '工廠': 'factory', '辦公室': 'office',
    '圖書館': 'library', '公園': 'park', '海灘': 'beach',
    '房間': 'room', '樓': 'building',
    '機場': 'airport', '車站': 'station', '碼頭': 'dock',
 '美国': 'United States', '中国': 'China', '俄罗斯': 'Russia',
    '欧洲': 'Europe', '亚洲': 'Asia', '中东': 'Middle East',
    '美國': 'United States', '中國': 'China', '俄羅斯': 'Russia',
    '歐洲': 'Europe', '亞洲': 'Asia', '中東': 'Middle East',
    '车': 'car', '汽车': 'car', '火车': 'train', '飞机': 'airplane', '船': 'ship',
    '車': 'car', '汽車': 'car', '火車': 'train', '飛機': 'airplane',
    '手机': 'mobile phone', '电脑': 'computer', '电视': 'television',
    '书': 'book', '文件': 'document', '照片': 'photo', '图片': 'image',
    '手機': 'mobile phone', '電腦': 'computer', '電視': 'television',
    '書': 'book', '圖片': 'image',
    '走': 'walking', '跑': 'running', '跳': 'jumping', '飞': 'flying',
    '坐': 'sitting', '躺': 'lying', '站': 'standing', '看': 'looking',
    '听': 'listening', '说': 'speaking', '笑': 'smiling', '哭': 'crying',
    '唱': 'singing', '跳舞': 'dancing', '吃': 'eating', '喝': 'drinking',
    '工作': 'working', '学习': 'studying', '开车': 'driving',
    '打电话': 'making phone call', '拍照': 'taking photo',
    '采访': 'interviewing', '演讲': 'giving speech', '表演': 'performing',
    '比赛': 'competing', '战斗': 'fighting', '战争': 'war',
    '飛': 'flying',
    '聽': 'listening', '說': 'speaking',
    '學習': 'studying', '開車': 'driving',
    '打電話': 'making phone call',
    '採訪': 'interviewing', '演講': 'giving speech',
    '比賽': 'competing', '戰鬥': 'fighting', '戰爭': 'war',
    '白天': 'daytime', '夜晚': 'night', '早晨': 'morning', '黄昏': 'dusk',
    '黃昏': 'dusk',
    '晴天': 'sunny', '雨天': 'rainy', '雪天': 'snowy', '阴天': 'cloudy',
    '陰天': 'cloudy',
 '危机': 'crisis', '危险': 'dangerous',
    '平静': 'peaceful', '安静': 'quiet', '宁静': 'serene',
    '高兴': 'happy', '快乐': 'joyful', '开心': 'cheerful',
    '悲伤': 'sad', '难过': 'sad', '伤心': 'heartbreaking',
    '愤怒': 'angry', '生气': 'furious', '恐惧': 'fearful',
 '危機': 'crisis', '危險': 'dangerous',
    '平靜': 'peaceful', '安靜': 'quiet', '寧靜': 'serene',
    '高興': 'happy', '快樂': 'joyful', '開心': 'cheerful',
    '悲傷': 'sad', '難過': 'sad', '傷心': 'heartbreaking',
    '憤怒': 'angry', '生氣': 'furious', '害怕': 'scared', '恐懼': 'fearful',
    '导弹': 'missile',
    '武器': 'weapon', '坦克': 'tank', '军舰': 'warship',
    '導彈': 'missile', '軍艦': 'warship',
    '火': 'fire', '炸弹': 'bomb', '定时炸弹': 'time bomb',
    '地缘': 'geopolitical', '棋盘': 'chessboard',
    '投降': 'surrender', '谈判': 'negotiation',
    '炸彈': 'bomb', '定時炸彈': 'time bomb',
    '地緣': 'geopolitical', '棋盤': 'chessboard',
    '談判': 'negotiation',
    '马杜罗': 'President Maduro', '普京': 'President Putin',
    '拜登': 'President Biden', '特朗普': 'Donald Trump',
    '习近平': 'President Xi', '泽连斯基': 'President Zelensky',
    '内塔尼亚胡': 'Prime Minister Netanyahu',
    '金正恩': 'Supreme Leader Kim Jong-un',
    '委内瑞拉': 'Venezuela', '委国': 'Venezuela',
    '加拉加斯': 'Caracas', '乌克兰': 'Ukraine',
    '以色列': 'Israel', '巴勒斯坦': 'Palestine',
    '朝鲜': 'North Korea', '韩国': 'South Korea',
    '日本': 'Japan', '印度': 'India',
    '巴西': 'Brazil', '哥伦比亚': 'Colombia',
    '古巴': 'Cuba', '阿根廷': 'Argentina',
    '沙特': 'Saudi Arabia', '伊朗': 'Iran',
    '伊拉克': 'Iraq', '叙利亚': 'Syria',
    '安理会': 'UN Security Council', '海牙': 'The Hague',
    '否决权': 'veto power', '制裁': 'sanctions',
    '石油': 'oil, petroleum', '矿产': 'mineral resources',
    '油价': 'oil price', '能源': 'energy',
    '军方': 'military', '军心': 'military morale',
    '武装': 'armed forces', '枪杆': 'military power',
    '权力': 'power, authority', '政权': 'regime',
    '反对派': 'opposition', '选票': 'ballot, voting',
    '合法性': 'legitimacy',
    '难民': 'refugee', '流亡': 'exile',
    '审判': 'trial', '司法': 'judiciary',
    # 经济/金融/就业
    '经济': 'economy', '金融': 'finance', '股票': 'stock market',
    '投资': 'investment', '杠杆': 'leverage', '资金': 'capital, funds',
    '资金链': 'capital chain', '现金流': 'cash flow',
    '崩盘': 'market crash', '通胀': 'inflation',
    '裁员': 'layoff, job cuts', '就业': 'employment', '失业': 'unemployment',
    '工资': 'wage, salary', '存款': 'savings, deposit',
    '房贷': 'mortgage', '消费': 'consumption', '收入': 'income',
    '退休': 'retirement', '养老': 'elderly care, pension',
    '储蓄': 'savings', '保险': 'insurance',
    '柴米油盐': 'daily necessities', '物价': 'commodity prices',
    '岗位': 'job position', '替代': 'replacement, displacement',
    '自动化': 'automation', '算法': 'algorithm',
    # AI/科技
    '人工智能': 'artificial intelligence', '芯片': 'microchip',
    '数字化': 'digitalization', '编程': 'programming',
    '翻译': 'translation', '设计': 'design',
    '机器人': 'robot', '互联网': 'internet',
    # 情绪/基调补充

    '审慎': 'prudent, cautious', '务实': 'pragmatic',
    '理性': 'rational',



    '严肃': 'serious, solemn', '紧张': 'tense, intense', '贪婪': 'greedy, avaricious', '阴沉': 'gloomy, sinister', '动荡': 'turbulent, volatile', '悲凉': 'desolate, sorrowful', '算计': 'calculating, scheming', '沉闷': 'dull, stifling',
    '紧张, 危急': 'critical, urgent', '紧张, 贪婪': 'greedy, intense', '紧张, 压抑': 'oppressive, stifling', '紧张, 绝望': 'desperate, hopeless', '紧张, 阴沉': 'gloomy, sinister', '紧张, 动荡': 'turbulent, volatile', '紧张, 悲凉': 'desolate, sorrowful', '紧张, 算计': 'calculating, scheming', '紧张, 沉闷': 'dull, stifling', '紧张, 思辨': 'contemplative, thoughtful',
    '严肃, 冷峻': 'stern, austere', '严肃, 庄重': 'solemn, dignified', '严肃, 审慎': 'prudent, measured', '严肃, 沉思': 'pensive, reflective', '严肃, 凛然': 'grave, formidable',
    '悲壮, 崇高': 'tragic, heroic', '悲壮, 无助': 'helpless, devastated', '悲壮, 凄凉': 'bleak, desolate', '悲壮, 壮烈': 'heroic, valiant',
    '激昂, 自豪': 'proud, triumphant', '激昂, 热血': 'fervent, passionate', '激昂, 振奋': 'inspiring, uplifting', '激昂, 雄壮': 'majestic, grand',
    '温馨, 柔和': 'warm, tender', '温馨, 感动': 'touching, heartfelt', '温馨, 喜悦': 'joyful, blissful', '温馨, 宁静': 'serene, peaceful',
    '沉重, 悲痛': 'grief-stricken, mournful', '沉重, 压抑': 'heavy, oppressive', '沉重, 无奈': 'helpless, resigned', '沉重, 愧疚': 'remorseful, guilty',
 '悲壮': 'tragic, heroic',
    '沉重': 'heavy, somber', '振奋': 'inspiring, uplifting', '冷静': 'calm, composed',
    '焦虑': 'anxious, worried', '绝望': 'desperate, hopeless', '坚定': 'resolute, determined',
    '讽刺': 'ironic, satirical', '震撼': 'shocking, impactful', '忧郁': 'melancholic, gloomy',
    '激愤': 'indignant, outraged', '沉稳': 'steady, composed', '压抑': 'oppressive, stifling',
    '肃穆': 'solemn, reverent', '犀利': 'sharp, incisive',
    '嚴肅': 'serious, solemn', '緊張': 'tense, intense', '危急': 'critical, urgent', '貪婪': 'greedy, avaricious', '壓抑': 'oppressive, stifling', '絕望': 'desperate, hopeless', '陰沉': 'gloomy, sinister', '動蕩': 'turbulent, volatile', '悲涼': 'desolate, sorrowful', '算計': 'calculating, scheming', '沉悶': 'dull, stifling', '思辨': 'contemplative, thoughtful', '激昂': 'passionate, stirring',
    '緊張, 危急': 'critical, urgent', '緊張, 貪婪': 'greedy, intense', '緊張, 壓抑': 'oppressive, stifling', '緊張, 絕望': 'desperate, hopeless', '緊張, 陰沉': 'gloomy, sinister', '緊張, 動蕩': 'turbulent, volatile', '緊張, 悲涼': 'desolate, sorrowful', '緊張, 算計': 'calculating, scheming', '緊張, 沉悶': 'dull, stifling', '緊張, 思辨': 'contemplative, thoughtful',
    '溫馨': 'warm, tender', '輕鬆': 'relaxed, lighthearted', '冷靜': 'calm, composed',
    '肅穆': 'solemn, reverent', '凝重': 'grave, dignified',
    '赌': 'gambling', '筹码': 'bargaining chip',
    '防线': 'defense line', '压舱石': 'ballast',
    '后路': 'retreat route', '退路': 'way out',
    '金山': 'gold mountain, wealth', '肥差': 'lucrative post',
    '食品': 'food supplies', '底层': 'grassroots, bottom class',
    # 通用生活/日常领域（确保任何主题都有基础翻译覆盖）
    '厨房': 'kitchen', '食材': 'ingredients', '烹饪': 'cooking',
    '菜': 'dish, cuisine', '肉': 'meat', '蔬菜': 'vegetables',
    '水果': 'fruit', '米饭': 'rice', '面条': 'noodles',
    '汤': 'soup', '调料': 'seasoning', '刀': 'knife',
    '锅': 'pot, pan', '碗': 'bowl', '盘子': 'plate',
    '烤箱': 'oven', '冰箱': 'refrigerator',
    # 旅游/风光
    '湖泊': 'lake', '瀑布': 'waterfall', '秋色': 'autumn colors',
    '山峰': 'mountain peak', '峡谷': 'canyon, gorge',
    '海滩': 'beach', '岛屿': 'island', '日出': 'sunrise',
    '日落': 'sunset', '云海': 'sea of clouds', '雪景': 'snowscape',
    '花海': 'flower field', '草原': 'grassland, prairie',
    '古镇': 'ancient town', '寺庙': 'temple', '教堂': 'church',
    '城堡': 'castle', '宫殿': 'palace',
    # 情感/生活
    '温馨': 'warm, cozy', '轻松': 'relaxed, lighthearted',
    '浪漫': 'romantic', '幸福': 'happy, blissful',
    '孤独': 'lonely, solitary', '思念': 'missing, longing',
    '回忆': 'memory, reminiscence', '成长': 'growth, coming of age',
    '奋斗': 'struggle, striving', '梦想': 'dream, aspiration',
    '家庭': 'family', '朋友': 'friend', '爱情': 'love',
    '孩子': 'child', '母亲': 'mother', '父亲': 'father',
    # 教育/知识
    '课堂': 'classroom', '考试': 'examination', '毕业': 'graduation',
    '书籍': 'books', '知识': 'knowledge', '智慧': 'wisdom',
    # 健康/运动
    '跑步': 'running', '游泳': 'swimming', '瑜伽': 'yoga',
    '健身': 'fitness', '健康': 'health',
    # 自然/环境
    '雨': 'rain', '雪': 'snow', '风': 'wind',
    '雷': 'thunder', '彩虹': 'rainbow', '雾': 'fog, mist',
    '星空': 'starry sky', '月亮': 'moon', '阳光': 'sunlight',
    '树': 'tree', '花': 'flower', '草': 'grass',
    '河': 'river', '溪': 'stream', '泉': 'spring',
}

_COMMON_ASR_ERROR_DICT = {
    '委内日拉': '委内瑞拉', '委内日瑞拉': '委内瑞拉', '委内瑞士': '委内瑞拉', '委内瑞典': '委内瑞拉',
    '送动': '松动', '宋动': '松动',
    '高枕无优': '高枕无忧',
    '战车尚': '战车上',
    '否决劝': '否决权', '否决全': '否决权',
    '压仓石': '压舱石',
    '走刚丝': '走钢丝', '走港丝': '走钢丝',
    '串息': '喘息',
    '干遇': '干预',
    '前少': '前哨',
    '博一牌': '博弈牌',
    '松洞': '松动',
    '憲責': '宪责',
    '護著': '护着', '攥著': '攥着', '握著': '握着',
    '趁著': '趁着', '等著': '等着', '看著': '看着', '走著': '走着', '拿著': '拿着', '站著': '站着',
    '震盪': '震荡',
    '默認': '默认',
    '巴叙利亚': '西莉亚', '西利亚': '西莉亚',
    '俄军斯': '俄罗斯',
    '哥利比亚': '哥伦比亚',
    '孟加拉加斯': '加拉加斯',
    '海法': '海牙',
    '約旦': '一旦',
    '左歐盟': '左翼盟友', '左欧盟友': '左翼盟友',
    '防空性': '防守性',
    '司法国': '司法方面', '司方面': '司法方面', '合法国': '合法性',
    '底瑞': '底层',
    '以军舰': '军队', '塞以军': '塞给军队',
    '朝军舰': '军队', '塞朝军舰': '塞给军队', '压朝军舰': '压在军队',
    '朝军舰高层': '军队高层', '朝军舰动摇': '军队动摇',
    '朝军舰觉得': '军队觉得', '朝军舰的': '军队的',
    '只朝军舰': '只要军队',
    '乡里': '想来',
    '退倒': '退',
    '好赌': '而赌',
    '南非常': '就非常',
    '防空间': '的空间',
    '核武器派': '核武和派',
    '外号第一战斗机': '外号第一夫人',
    '支立': '织起',
    '压以军': '压在军',
    '塞以': '塞给',
    '压以': '压在',
    '海泰国际': '海牙国际', '泰国际': '在国际', '好泰': '好在',
    '海泰': '海牙',
    '法国的审判': '法庭的审判',
    '法国石油': '设法让石油',
    '想办法国': '想办法让',
    '去巴西方': '去换西方',
    '拉美军国': '拉美军事大国', '拉美军一根': '拉美军事一根',
    '华好的': '最好的',
    '只以军': '只要军队',
    '塞以军舰': '塞给军队',
    '压以军舰': '压在军队',
    '以军舰的': '军队的',
    '以军舰觉得': '军队觉得',
    '以军舰高层': '军队高层',
    '以军舰动摇': '军队动摇',
    '法国政党': '方面政党',
    '熬日本': '熬日子',
    '的日本也': '的日子也',
    '变成了异常': '变成了一种病',
    '海中国际': '海牙国际',
    '好中国际': '好在国际',
    '眼中国好': '眼中最好',
    '约旦失去': '一旦失去',
    '北韩有着': '北约有着',
    '两个泰国': '两个大国',
    # 日常/经济/就业常见ASR错误
    '柴米油眼': '柴米油盐',
    '资金炼': '资金链',
    '存购': '存够',
    '行一行': '心一横',
    '报复梦': '暴富梦',
    '内联储': '美联储',
    '联储': '联储',
    '加杠': '加杠杆',
    '去杠': '去杠杆',
    '现壮': '现状',
    '保住现': '保持现',
    '稳住现': '稳住现状',
    '就也': '就业',
    '岗位被': '岗位被',
    '替代岗': '替代岗位',
    '裁圆': '裁员',
    '失也': '失业',
    '工姿': '工资',
    '存坎': '存款',
    '房贷压': '房贷压力',
    '消费降': '消费降级',
    '收入减': '收入减少',
    '退修': '退休',
    '养劳': '养老',
    '储需': '储蓄',
    '保险杠': '保险杠',
    '保显': '保险',
    '柴米油': '柴米油盐',
    '油盐酱': '油盐酱醋',
    '暴复梦': '暴富梦',
    '报富梦': '暴富梦',
    '金炼断了': '资金链断了',
    '资金炼断了': '资金链断了',
}

def _levenshtein_distance(s1, s2):
    if len(s1) < len(s2):
        return _levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = prev_row[j + 1] + 1
            deletions = curr_row[j] + 1
            substitutions = prev_row[j] + (c1 != c2)
            curr_row.append(min(insertions, deletions, substitutions))
        prev_row = curr_row
    return prev_row[-1]

def _auto_correct_asr(text, known_entities):
    """基于已知实体的编辑距离ASR纠错
    
    改进：支持2字实体纠错（如"经济"、"就业"），
    但对2字实体要求更严格的匹配（编辑距离必须为1且首字相同），
    避免误纠错。
    """
    if not text or not known_entities:
        return text
    
    # 分离2字实体和3字以上实体
    short_entities = {e for e in known_entities if len(e) == 2}
    long_entities = {e for e in known_entities if len(e) >= 3}
    
    corrected = text
    
    # 先处理长实体（3字以上），逻辑不变
    if long_entities:
        entity_lens = set(len(e) for e in long_entities)
        for elen in sorted(entity_lens, reverse=True):
            for i in range(len(text) - elen + 1):
                word = text[i:i+elen]
                if not _RE_HOT_048.match(word):
                    continue
                if word in long_entities:
                    continue
                for entity in long_entities:
                    if len(entity) != elen:
                        continue
                    dist = _levenshtein_distance(word, entity)
                    if len(entity) <= 3:
                        max_dist = 1
                    elif len(entity) <= 5:
                        max_dist = 1
                    else:
                        max_dist = 2
                    if 0 < dist <= max_dist:
                        corrected = corrected.replace(word, entity)
                        break
    
    # 处理2字实体：要求首字相同且编辑距离为1（同音/近音替换）
    if short_entities:
        for i in range(len(corrected) - 1):
            word = corrected[i:i+2]
            if not re.match(r'^[\u4e00-\u9fff]{2}$', word):
                continue
            if word in short_entities:
                continue
            for entity in short_entities:
                if word[0] != entity[0]:
                    continue  # 首字必须相同
                dist = _levenshtein_distance(word, entity)
                if dist == 1:
                    corrected = corrected[:i] + entity + corrected[i+2:]
                    break
    
    return corrected

def _fix_whisper_repeated_chars(text):
    """修复Whisper语音识别产生的重复字错误
    
    常见模式：最后一个字被重复2-3次
    例如："關係係係" → "關係", "的的了" → "的"
    """
    if not text:
        return text
    text = re.sub(r'(.)\1{2,}', r'\1', text)
    text = re.sub(r'(.{2})\1{1,}', r'\1', text)
    return text
