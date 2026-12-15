"""图片格式识别与尺寸解析工具。

为什么不用文件后缀判断类型？
    后缀可以被随意篡改（把 .exe 改成 .jpg），所以必须读取"文件头魔数"来判断真实格式。

为什么手写解析尺寸而不引入 Pillow？
    这里只需要宽高两个数字，手写解析可以避免给项目增加一个较重的二进制依赖；
    如果后续需要压缩、裁剪、EXIF 纠正，再引入 Pillow 替换本模块即可。
"""

# JPEG 中表示"帧开始"的标记（SOF0~SOF15，排除 0xC4/0xC8/0xCC 这三个非 SOF 标记）
_JPEG_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


def detect_image_format(data: bytes) -> str | None:
    """通过文件头判断图片真实格式，返回 png / jpeg / webp，无法识别返回 None。"""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    # WebP 的结构是 "RIFF" + 4 字节长度 + "WEBP"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def read_image_size(data: bytes, fmt: str) -> tuple[int | None, int | None]:
    """解析图片宽高，失败时返回 (None, None)（不影响上传，仅前端占位尺寸失效）。"""
    try:
        if fmt == "png":
            # PNG：8 字节签名 + 4 字节长度 + 4 字节 "IHDR"，随后 4 字节宽、4 字节高
            width = int.from_bytes(data[16:20], "big")
            height = int.from_bytes(data[20:24], "big")
            return width, height

        if fmt == "jpeg":
            return _read_jpeg_size(data)

        if fmt == "webp":
            return _read_webp_size(data)
    except (IndexError, ValueError):
        return None, None
    return None, None


def _read_jpeg_size(data: bytes) -> tuple[int, int] | None:
    """遍历 JPEG 的段结构，找到 SOF 段读取宽高。"""
    index = 2  # 跳过开头的 FFD8
    total = len(data)
    while index + 9 < total:
        # 段必须以 0xFF 开头
        if data[index] != 0xFF:
            index += 1
            continue

        marker = data[index + 1]
        # 命中 SOF 段：段内结构为 [长度2][精度1][高2][宽2]
        if marker in _JPEG_SOF_MARKERS:
            height = int.from_bytes(data[index + 5 : index + 7], "big")
            width = int.from_bytes(data[index + 7 : index + 9], "big")
            return width, height

        # 其它段：按段长度向后跳过
        segment_length = int.from_bytes(data[index + 2 : index + 4], "big")
        if segment_length < 2:
            break
        index += 2 + segment_length

    return None  # 没找到 SOF 段


def _read_webp_size(data: bytes) -> tuple[int, int] | None:
    """WebP 有三种编码方式，宽高的存放位置各不相同。"""
    chunk = data[12:16]

    if chunk == b"VP8 ":  # 有损压缩：宽高各占 2 字节（低 14 位有效）
        width = int.from_bytes(data[26:28], "little") & 0x3FFF
        height = int.from_bytes(data[28:30], "little") & 0x3FFF
        return width, height

    if chunk == b"VP8L":  # 无损压缩：14 位位域打包
        bits = data[21:25]
        width = 1 + (((bits[1] & 0x3F) << 8) | bits[0])
        height = 1 + (((bits[3] & 0x0F) << 10) | (bits[2] << 2) | ((bits[1] & 0xC0) >> 6))
        return width, height

    if chunk == b"VP8X":  # 扩展格式：3 字节画布宽高（存的是"实际值 - 1"）
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height

    return None
