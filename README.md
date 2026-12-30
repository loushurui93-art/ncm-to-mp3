# 声纹 · 音乐转 MP3

一款本地运行的 Windows 桌面音频转换工具，支持 NCM、部分 QQ 音乐加密音频，以及 FLAC、WAV、M4A、OGG 转 MP3。界面使用 Python / Tkinter 编写，发布版内置 FFmpeg，无需单独安装 Python 或 FFmpeg。

**[下载 Windows 可执行文件](https://github.com/loushurui93-art/ncm-to-mp3/releases/latest)** · **[使用指南](#使用指南)** · **[从源码运行](#从源码运行)**

## 功能特点

- 支持拖放、批量添加文件和扫描文件夹。
- 全程在本机转换，不上传音频或密钥。
- 需要转码时输出 320 kbps MP3。
- 加密文件内部已经是 MP3 时直接提取音频流，不重新编码。
- NCM 转换可保留标题、艺术家、专辑和封面信息。
- 同名输出自动命名为 `文件名 (1).mp3`、`文件名 (2).mp3`，不覆盖已有文件。
- 提供图形界面和命令行两种使用方式。

## 支持格式

| 类型 | 扩展名 | 密钥要求 |
| --- | --- | --- |
| 网易云音乐加密音频 | `.ncm` | 通常可直接从文件恢复密钥 |
| 普通音频 | `.flac`、`.wav`、`.m4a`、`.ogg` | 不需要密钥 |
| QQ 音乐旧版加密音频 | `.qmc0`、`.qmc2`、`.qmc3`、`.qmcflac`、`.qmcogg`、`.tkm` 等 | 内嵌密钥的变体可直接转换 |
| QQ 音乐新版加密音频 | `.mflac`、`.mflac0`、`.mgg`、`.mgg1`、`.mggl` 等 | 取决于封装类型，见下文 |

完整的 QQ 音乐扩展名列表见 [`qmc_decoder.py`](qmc_decoder.py)。

> [!IMPORTANT]
> **并非所有 QQ 音乐文件都能无密钥转换。** QTag、PcV1Legacy 等文件通常包含可自动提取的密钥；STag、MusicEx 文件通常不包含密钥，必须由用户提供自己对应歌曲的 EKey，或安卓 QQ 音乐的 `player_process_db` 密钥库。仅凭缺少密钥的加密文件本身，无法保证完成解密。

> [!NOTE]
> **320 kbps 不等于无损。** FLAC、WAV 转 MP3 会丢失部分音频信息；M4A、OGG、MGG 等有损音频再次编码也可能进一步损失音质。只有源音频已经是 MP3、程序直接提取音频流时，才不会发生重新编码带来的损失。

## 使用指南

### 1. 下载并启动

1. 打开 [Releases 页面](https://github.com/loushurui93-art/ncm-to-mp3/releases/latest)。
2. 下载 `NCM.MP3.exe`。
3. 在 64 位 Windows 上双击运行，无需安装依赖。

发布版未购买代码签名证书。如果 Windows SmartScreen 显示提示，请先确认下载地址是本仓库的 Releases 页面，并核对发布说明中的 SHA-256 校验值。

### 2. 转换文件

1. 将音乐文件拖入窗口，或点击“添加文件”／“添加文件夹”。
2. 在“保存到”一栏选择输出目录。默认目录是当前用户下的 `Music\MP3输出`。
3. 点击“开始转换”。
4. 转换完成后点击“打开输出目录”查看 MP3 文件。

普通 FLAC、WAV、M4A、OGG 和内嵌密钥的 NCM、QMC 文件不需要进行密钥设置。

### 3. 转换缺少内嵌密钥的 QQ 音乐文件

如果文件属于 STag 或 MusicEx 类型：

1. 点击主界面的“QQ 密钥设置”。
2. 填写该歌曲、该音质资源对应的 **EKey**；或者选择安卓 QQ 音乐中的 **`player_process_db`** 文件。
3. 返回主界面开始转换。

EKey 与具体歌曲资源对应，并不通用。密钥库中通常需要有目标歌曲的记录；如果转换失败，请确认密钥与文件匹配。密钥仅在本次本地转换中使用，软件不会上传。

### 4. 常见问题

#### 提示“文件没有内嵌密钥”

这是文件封装方式的限制，不是普通 FLAC 或 NCM 的转换问题。请提供匹配的 EKey 或密钥库；删除密钥输入界面并不能让文件免密钥解密。

#### 提示“无法识别音频格式”或“MP3 转码失败”

源文件可能损坏、未完整下载，或使用了当前版本尚未支持的新封装。请保留原始文件，并在 Issues 中提供文件扩展名、客户端版本和完整错误信息。

#### 输出目录里出现带编号的文件

同名文件已经存在。程序会自动添加编号，避免覆盖之前的转换结果。

## 从源码运行

建议使用 Windows 和 Python 3.13；代码使用了 Python 3.10 及以上版本的类型注解语法。

```powershell
git clone https://github.com/loushurui93-art/ncm-to-mp3.git
cd ncm-to-mp3
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python app.py
```

### 命令行转换

普通音频或 NCM：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.ncm" "专辑.flac" --output-dir "MP3输出"
```

QQ 音乐文件使用单曲 EKey：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.mgg" --ekey "你的EKey" --output-dir "MP3输出"
```

QQ 音乐文件使用密钥库：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.mgg" --ekey-db "player_process_db" --output-dir "MP3输出"
```

每个文件的转换结果以 UTF-8 JSON 输出；只要有一个文件失败，进程退出码即为 `1`。

## 构建 Windows 可执行文件

安装依赖后运行：

```powershell
.\.venv\Scripts\python build.py
```

`build.py` 使用 PyInstaller 构建单文件程序，并内置 FFmpeg、图标和 QMC 第三方许可证。输出文件为项目根目录下的 `NCM转MP3.exe`，中间文件位于 `.build`。

## 项目结构

```text
app.py             桌面界面、拖放、批量任务和密钥设置
ncm_converter.py   NCM、普通音频转换及统一命令行入口
qmc_decoder.py     QMC v1/v2 封装解析和解密
build.py           PyInstaller 打包脚本
app.ico            应用图标
requirements.txt   固定版本的 Python 依赖
QMC_LICENSE.txt    QMC 解码实现的第三方许可证
```

## 参与贡献

欢迎提交 Issue 或 Pull Request。格式支持问题请注明源文件扩展名、音乐客户端版本、完整错误信息，以及文件是否具有内嵌密钥；不要在 Issue 中公开个人 EKey、登录凭据或其他隐私数据。

## 许可证与致谢

本项目主代码以 [MIT License](LICENSE) 发布。

QMC 解码实现适配自 [Afle520/music-geshizhuanhuan](https://github.com/Afle520/music-geshizhuanhuan)，其 MIT 许可证保留在 [`QMC_LICENSE.txt`](QMC_LICENSE.txt)。项目还使用了 FFmpeg、PyCryptodome、Mutagen、imageio-ffmpeg、tkinterdnd2、PyInstaller 和 Pillow，感谢这些开源项目及其维护者。

请仅转换你有权访问和使用的音频文件，并遵守所在地区的法律及音乐平台服务条款。
