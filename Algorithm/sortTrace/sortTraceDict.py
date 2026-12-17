"""sortTraceDict — 排序工具的可选声明配置与界面文案。"""
from dataclasses import dataclass

from sortTraceCore import ALGORITHM_KEYS, MIN_SIZE, MAX_SIZE

TOOL_INFO = {
    'desc': '排序算法演示：六种经典排序的柱状图逐步播放、计数器与状态对照',
    'features': ['冒泡/选择/插入/快速/归并/堆排序', '不可变帧快照，支持播放、步进、拖动与反向',
                 '当前下标、已定位区间、比较次数与写入次数同步显示',
                 '随机、逆序与自定义数组，支持重复值和负数'],
    'requires': ['numpy', 'matplotlib'],
}


@dataclass(frozen=True)
class AlgorithmInfo:
    key: str
    label: str
    stable: bool
    time_best: str
    time_average: str
    time_worst: str
    space: str
    description: str


ALGORITHMS = (
    AlgorithmInfo('bubble', '冒泡排序', True, 'O(n)', 'O(n²)', 'O(n²)', 'O(1)',
                  '相邻元素比较并交换，每轮把当前最大值移到右端。'),
    AlgorithmInfo('selection', '选择排序', False, 'O(n²)', 'O(n²)', 'O(n²)', 'O(1)',
                  '每轮选出未排序区间的最小值，放到左端。'),
    AlgorithmInfo('insertion', '插入排序', True, 'O(n)', 'O(n²)', 'O(n²)', 'O(1)',
                  '把当前元素向左逐步交换，维持左侧前缀有序。'),
    AlgorithmInfo('quick', '快速排序', False, 'O(n log n)', 'O(n log n)', 'O(n²)', 'O(log n)',
                  'Lomuto 划分；以区间末元素为基准，递归排序两侧。'),
    AlgorithmInfo('merge', '归并排序', True, 'O(n log n)', 'O(n log n)', 'O(n log n)', 'O(n)',
                  '自顶向下归并；相等时取左支，保持稳定。'),
    AlgorithmInfo('heap', '堆排序', False, 'O(n log n)', 'O(n log n)', 'O(n log n)', 'O(1)',
                  '建立大顶堆，再不断把堆顶交换到右端。'),
)
ALGORITHM_BY_KEY = {item.key: item for item in ALGORITHMS}

TEXT = {
    'title': 'sortTrace — 排序算法逐步演示',
    'window': ('绿色表示当前有序区或已确定最终位置；橙色表示当前比较；红色表示交换或写入。\n'
               '冒泡、插入在左侧/右侧维护有序区；选择维护左侧前缀；堆维护右侧后缀；'
               '快速排序的基准可分散定位；归并在左支合并后定位有序前缀。\n'
               '比较次数统计元素间比较；写入次数按数组赋值计，交换记 2 次。'),
    'help_title': '排序演示说明',
    'settings': ' 排序设置 ',
    'algorithm_array': '算法与数组',
    'speed_label': '速度(帧/秒):',
    'algorithm': '算法:',
    'size': '元素数量:',
    'default_size': 18,
    'array': ' 数组数据 ',
    'array_hint': '逗号分隔（中文/英文均可）',
    'random': '随机',
    'reverse': '逆序',
    'apply': '应用',
    'building': '正在生成排序轨迹…',
    'failed': '排序轨迹生成失败',
    'info_title': ' 当前排序状态 ',
    'status_labels': ('算法', '步骤', '比较次数', '写入次数', '当前下标',
                      '有序/已定位', '操作'),
    'legend': ('Unsorted', 'Current comparison', 'Swap / write', 'Sorted / fixed'),
    'errors': {
        'title': '参数错误',
        'values_empty': '请输入至少两个数值',
        'values_gap': '逗号之间不能为空',
        'values_invalid': '数组中含有非法数值',
        'size_integer': '元素数量必须是整数',
        'size_range': '元素数量必须在 {low}–{high} 之间',
        'build': '生成失败',
        'play': '播放失败',
    },
}


def validate_config():
    if tuple(item.key for item in ALGORITHMS) != ALGORITHM_KEYS:
        raise AssertionError('算法配置必须按 Core 的稳定键顺序注册')
    if tuple(item.key for item in ALGORITHMS if item.stable) != ('bubble', 'insertion', 'merge'):
        raise AssertionError('算法稳定性配置错误')


def _self_test():
    validate_config()
    print(f'SORTTRACE_DICT_SELFTEST_OK {len(ALGORITHMS)}')
