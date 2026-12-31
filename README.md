# 声纹 · 音乐转 MP3

一款本地运行的 Windows 桌面音频转换工具，支持 NCM、QQ 音乐加密音频，以及 FLAC、WAV、M4A、OGG 转 MP3。界面使用 Python / Tkinter 编写，发布版内置 FFmpeg，无需单独安装 Python 或 FFmpeg。

**[下载 Windows 可执行文件](https://github.com/loushurui93-art/ncm-to-mp3/releases/latest)** · **[使用指南](#使用指南)** · **[从源码运行](#从源码运行)**

## 功能特点

- 支持拖放、批量添加文件和扫描文件夹。
- MusicEx 类型的 `.mgg`、`.mflac` 默认自动读取本机 QQ 音乐登录状态并获取 EKey，无需手动填写密钥。
- 音频在本机解密和转码，不上传音频文件；自动取钥仅连接 QQ 音乐官方接口。
- 需要转码时输出 320 kbps MP3。
- 加密文件内部已经是 MP3 时直接提取音频流，不重新编码。
- NCM 转换可保留标题、艺术家、专辑和封面信息。
- 同名输出自动命名为 `文件名 (1).mp3`、`文件名 (2).mp3`，不覆盖已有文件。
- 提供图形界面和命令行两种使用方式。

## 支持格式

| 类型 | 扩展名 | 密钥获取方式 |
| --- | --- | --- |
| 网易云音乐加密音频 | `.ncm` | 通常可直接从文件恢复密钥 |
| 普通音频 | `.flac`、`.wav`、`.m4a`、`.ogg` | 不需要密钥 |
| QQ 音乐旧版加密音频 | `.qmc0`、`.qmc2`、`.qmc3`、`.qmcflac`、`.qmcogg`、`.tkm` 等 | 固定密钥或内嵌密钥可自动处理 |
| QQ 音乐 MusicEx 加密音频 | `.mgg`、`.mflac`、`.mmp4`、`.mgg0`、`.mflac0` 等 | 默认通过本机 QQ 音乐登录状态自动取钥 |
| QQ 音乐 STag 加密音频 | 扩展名取决于下载版本 | 暂不支持自动取钥，命令行仍可指定 EKey 或密钥库 |

完整的 QQ 音乐扩展名列表见 [`qmc_decoder.py`](qmc_decoder.py)。

> [!IMPORTANT]
> **“自动取钥”不等于“真正不需要密钥”，也不等于绕过会员权限。** MusicEx 文件本身不包含 EKey，软件会使用当前电脑上的 QQ 音乐登录状态，向 QQ 音乐官方 `GetEVkey` 接口请求匹配密钥。因此需要联网、登录桌面版 QQ 音乐，并且当前账号必须有权访问对应歌曲资源。软件不包含 Sunwoo 的闭源 KQD 密钥服务，也不能保证转换所有会员加密文件。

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

普通 FLAC、WAV、M4A、OGG 和内嵌密钥的 NCM、QMC 文件不需要登录 QQ 音乐。

### 3. 自动转换 MusicEx QQ 音乐文件

1. 启动桌面版 QQ 音乐并登录，确认当前账号可以播放或下载对应歌曲资源。
2. 保持本工具与 QQ 音乐以相同权限运行。例如 QQ 音乐使用管理员权限时，本工具也需使用管理员权限。
3. 直接添加 `.mgg` 或 `.mflac` 文件并开始转换，无需打开密钥设置或填写 EKey。
4. 软件自动读取登录状态、获取匹配 EKey，然后在本机解密并转成 MP3。

自动取钥时，软件会向 QQ 音乐官方接口发送账号标识、短期登录凭据、歌曲 MID 和资源文件名；不会上传音频内容。凭据仅保存在当前进程内存中，不写入配置或转换历史。

### 4. 常见问题

#### 提示“未找到可用的 QQ 音乐登录状态”

请启动并登录桌面版 QQ 音乐后重试。如果 QQ 音乐以管理员身份运行，本工具也需要相同权限。QQ 音乐更新后内部存储格式可能变化，可尝试重新登录。

#### 提示“当前账号没有此歌曲资源的访问权限”

QQ 音乐官方接口拒绝了当前资源的取钥请求。请确认会员、单曲购买或地区访问权限；删除密钥输入界面并不能绕过这些限制。

#### 提示“无法识别音频格式”或“MP3 转码失败”

源文件可能损坏、未完整下载，或使用了当前版本尚未支持的新封装。请保留原始文件，并在 Issues 中提供文件扩展名、客户端版本和完整错误信息。不要公开个人 EKey、登录令牌或账号信息。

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

QQ 音乐 MusicEx 文件默认自动取钥：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.mgg" --output-dir "MP3输出"
```

命令行仍保留手动后备方式。使用单曲 EKey：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.mgg" --ekey "你的EKey" --output-dir "MP3输出"
```

使用安卓 QQ 音乐密钥库：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.mgg" --ekey-db "player_process_db" --output-dir "MP3输出"
```

每个文件的转换结果以 UTF-8 JSON 输出；只要有一个文件失败，进程退出码即为 `1`。

## 构建 Windows 可执行文件

安装依赖后运行：

```powershell
.\.venv\Scripts\python build.py
```

`build.py` 使用 PyInstaller 构建单文件程序，并内置 FFmpeg、图标和第三方许可证。输出文件为项目根目录下的 `NCM转MP3.exe`，中间文件位于 `.build`。

## 项目结构

```text
app.py              桌面界面、拖放和批量任务
ncm_converter.py    NCM、QQ 音乐和普通音频转换及统一命令行入口
qmc_decoder.py      QMC v1/v2 封装解析和解密
qq_ekey.py          本机 QQ 音乐登录状态读取和官方接口自动取钥
build.py            PyInstaller 打包脚本
app.ico             应用图标
requirements.txt    固定版本的 Python 依赖
QMC_LICENSE.txt     QMC 解码实现的第三方许可证
QMUNLOCK_LICENSE.txt 自动取钥实现的第三方许可证
```

## 参与贡献

欢迎提交 Issue 或 Pull Request。格式支持问题请注明源文件扩展名、音乐客户端版本、完整错误信息，以及文件是否具有内嵌密钥；不要在 Issue 中公开个人 EKey、登录凭据或其他隐私数据。

## 许可证与致谢

本项目主代码以 [MIT License](LICENSE) 发布。

QMC 解码实现适配自 [Afle520/music-geshizhuanhuan](https://github.com/Afle520/music-geshizhuanhuan)，其 MIT 许可证保留在 [`QMC_LICENSE.txt`](QMC_LICENSE.txt)。自动取钥流程适配自 [mary20050520/qmunlock](https://github.com/mary20050520/qmunlock)，其 MIT 许可证保留在 [`QMUNLOCK_LICENSE.txt`](QMUNLOCK_LICENSE.txt)。项目还使用了 FFmpeg、PyCryptodome、Mutagen、imageio-ffmpeg、tkinterdnd2、PyInstaller 和 Pillow，感谢这些开源项目及其维护者。

请仅转换你有权访问和使用的音频文件，并遵守所在地区的法律及音乐平台服务条款。
