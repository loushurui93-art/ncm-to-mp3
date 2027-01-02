# 声纹 · 音频格式转换

> 把音乐文件拖进来，选择格式，剩下的交给它。免费开源、本地处理，没有会员限制，也不上传音频文件。

[![GitHub release](https://img.shields.io/github/v/release/loushurui93-art/ncm-to-mp3?label=%E4%B8%8B%E8%BD%BD%E7%89%88%E6%9C%AC)](https://github.com/loushurui93-art/ncm-to-mp3/releases/latest)
[![Platform](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%2064--bit-0078D6)](https://github.com/loushurui93-art/ncm-to-mp3)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![License](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-MIT-brightgreen)](LICENSE)

**[下载 Windows 程序](https://github.com/loushurui93-art/ncm-to-mp3/releases/latest) · [快速上手](#快速上手) · [命令行用法](#命令行用法) · [常见问题](#常见问题)**

![声纹的实际运行界面：批量任务、输出格式、密钥库和转换进度](docs/app-screenshot.png)

## 它能做什么？

声纹可以把网易云 NCM、QQ 音乐加密音频和常见音频文件，统一转换成你需要的格式。整个音频解密和转码过程都在自己的电脑上完成。

- **拖入即转**：支持多选文件、拖放文件或文件夹，文件夹会递归扫描。
- **四种输出**：MP3、FLAC、OGG、WAV，一批文件统一输出。
- **避免重复编码**：源音频与目标格式一致时直接复制或提取，不重新编码。
- **保留音乐信息**：NCM 转换可保留标题、艺术家、专辑和封面。
- **不覆盖旧文件**：同名结果自动变成 `文件名 (1).扩展名`。
- **本地密钥库**：已经成功解密的 MusicEx 文件，其密钥可加密保存，之后离线复用。
- **无需配置环境**：发布版内置 FFmpeg，不需要单独安装 Python 或 FFmpeg。

## 输入与输出

| 输入类型 | 常见扩展名 | 如何处理 |
| --- | --- | --- |
| 网易云加密音频 | `.ncm` | 通常可直接恢复文件内密钥 |
| 普通音频 | `.flac`、`.wav`、`.m4a`、`.ogg` | 不需要密钥，直接转换 |
| QQ 音乐旧版加密音频 | `.qmc0`、`.qmc2`、`.qmc3`、`.qmcflac`、`.qmcogg`、`.tkm` 等 | 固定密钥或内嵌密钥可自动处理 |
| QQ 音乐 MusicEx | `.mgg`、`.mflac`、`.mmp4`、`.mgg0`、`.mflac0` 等 | 默认通过本机 QQ 音乐登录状态向官方接口取钥 |
| QQ 音乐 STag | 扩展名取决于下载版本 | 暂不支持自动取钥，可指定合法 EKey 或已有密钥库 |

完整的 QQ 音乐扩展名列表见 [`qmc_decoder.py`](qmc_decoder.py)。

| 输出格式 | 适合场景 | 当前编码设置 |
| --- | --- | --- |
| **MP3** | 手机、播放器、车载设备，兼容性优先 | LAME，320 kbps |
| **FLAC** | 无损归档、保留解码后的完整音频数据 | FLAC，压缩等级 8 |
| **OGG** | 兼顾体积与质量 | Vorbis，质量等级 8 |
| **WAV** | 音频编辑、后期处理 | 24 位 PCM |

> [!NOTE]
> **换格式不等于提升音质。** 有损音频转成 FLAC 或 WAV，不会恢复已经丢失的信息；有损格式之间再次编码还可能继续损失音质。只有源格式与目标格式一致时，程序才会直接复制或提取音频流，避免重新编码。

## 快速上手

### 1. 下载并打开

1. 打开 [Releases 页面](https://github.com/loushurui93-art/ncm-to-mp3/releases/latest)。
2. 下载 `NCM.MP3.exe`，在 64 位 Windows 上双击运行。
3. 如果 SmartScreen 提示，请先确认文件来自本仓库 Releases，并核对发布说明中的 SHA-256。发布版目前未购买代码签名证书。

### 2. 添加音乐

将文件拖进窗口，或者点击：

- **添加文件**：一次选择一个或多个音频文件。
- **添加文件夹**：递归扫描文件夹中的全部受支持音频。

普通 FLAC、WAV、M4A、OGG，以及内嵌密钥的 NCM、QMC 文件，不需要登录 QQ 音乐。

### 3. 选择格式并开始

1. 在右下方 **输出格式** 中选择 `MP3`、`FLAC`、`OGG` 或 `WAV`。
2. 在 **保存到** 中选择输出目录，默认是当前用户的 `Music\音频输出`。
3. 点击 **开始转换**。列表会显示格式、码率及是否未重新编码。
4. 完成后点击 **打开输出目录**；双击列表中的成功项可查看具体输出路径。

## QQ 音乐加密文件怎么用？

### 自动取钥

1. 启动并登录桌面版 QQ 音乐，确认当前账号有权播放或下载对应资源。
2. 保持声纹与 QQ 音乐以相同权限运行。例如 QQ 音乐使用管理员权限时，声纹也需要相同权限。
3. 添加 `.mgg` 或 `.mflac` 文件并开始转换，无需手动填写密钥。
4. 软件读取本机登录状态，向 QQ 音乐官方 `GetEVkey` 接口请求匹配 EKey，然后在本机解密和转换。

> [!IMPORTANT]
> **自动取钥不等于绕过会员权限。** MusicEx 文件本身不包含 EKey，仍需联网、有效的 QQ 音乐登录状态以及对应资源权限。软件不包含 Sunwoo 的闭源 KQD 密钥服务，也不能为无权限的新歌曲生成密钥。

### 本地密钥库

本地密钥库默认启用。手动 EKey、安卓 QQ 音乐数据库或官方接口提供的 EKey，只有在实际成功解密文件后才会保存。

- 同一文件的改名或移动副本可以根据文件 SHA-256 找到密钥，再次转换无需联网。
- 主界面的 **本地密钥库** 按钮可查看条目数量和保存位置。
- Windows 默认位置：`%LOCALAPPDATA%\NCM-to-MP3\ekeys.json`。
- EKey 由当前 Windows 用户的 DPAPI 加密，不保存 QQ 登录凭据，也不连接第三方密钥服务。
- 删除 `ekeys.json` 即可清空。该文件绑定当前 Windows 用户，不应作为通用密钥分享格式。

密钥库初始为空，只能复用已经成功取得并验证过的密钥，**不能绕过 QQ 音乐权限**。

## 命令行用法

普通音频或 NCM 默认输出 MP3：

```powershell
.\NCM转MP3.exe "歌曲.ncm" "专辑.flac" --output-dir "音频输出"
```

使用 `--format` 选择 `mp3`、`flac`、`ogg` 或 `wav`，一次可传入多个文件：

```powershell
.\NCM转MP3.exe "歌曲.ncm" "专辑.m4a" --format flac --output-dir "FLAC输出"
.\NCM转MP3.exe "歌曲1.wav" "歌曲2.wav" --format ogg --output-dir "OGG输出"
```

MusicEx 默认自动取钥：

```powershell
.\NCM转MP3.exe "歌曲.mgg" --format mp3 --output-dir "音频输出"
```

也可以手动使用合法取得的单曲 EKey 或安卓 QQ 音乐数据库：

```powershell
.\NCM转MP3.exe "歌曲.mgg" --ekey "你的EKey" --output-dir "音频输出"
.\NCM转MP3.exe "歌曲.mgg" --ekey-db "player_process_db" --output-dir "音频输出"
```

指定其他本地密钥库，或仅为本次命令禁用密钥库：

```powershell
.\NCM转MP3.exe "歌曲.mgg" --key-store "D:\我的密钥库.json" --output-dir "音频输出"
.\NCM转MP3.exe "歌曲.mgg" --no-key-store --output-dir "音频输出"
```

每个文件的结果以 UTF-8 JSON 输出；只要有一个文件失败，进程退出码即为 `1`。

## 隐私与安全

- 音频内容始终在本机处理，不会上传到本项目服务器。
- 自动取钥仅连接 QQ 音乐官方接口，会发送账号标识、短期登录凭据、歌曲 MID 和资源文件名，但不会发送音频内容。
- 登录凭据只存在于当前进程内存中，不写入配置、密钥库或转换历史。
- 本地 EKey 使用 Windows DPAPI 加密；其他 Windows 用户无法直接解密。
- 请仅转换你有权访问和使用的音频，不要在 Issue 中公开 EKey、登录令牌或账号信息。

## 常见问题

### 提示“未找到可用的 QQ 音乐登录状态”

启动并登录桌面版 QQ 音乐后重试，并确保两个程序权限一致。QQ 音乐更新后内部存储格式可能变化，可尝试重新登录。

### 提示“当前账号没有此歌曲资源的访问权限”

QQ 音乐官方接口拒绝了取钥请求。请确认会员、单曲购买或地区访问权限；删除密钥输入界面并不能绕过这些限制。

### 提示“无法识别音频格式”或“转码失败”

源文件可能损坏、未完整下载，或使用了当前版本尚未支持的新封装。请保留原文件，并在 Issue 中提供扩展名、客户端版本和完整错误信息，不要附带个人凭据。

### 为什么输出文件带 `(1)`、`(2)`？

输出目录里已有同名文件。程序会自动编号，避免覆盖之前的转换结果。

### 转换成 FLAC 后体积为什么更大？

FLAC 的无损是指不丢失当前解码后的音频数据，不代表能恢复源文件曾经丢失的信息。有损源转成 FLAC 后体积变大是正常现象。

## 从源码运行

建议使用 Windows 和 Python 3.13；代码使用 Python 3.10 及以上版本的类型注解语法。

```powershell
git clone https://github.com/loushurui93-art/ncm-to-mp3.git
cd ncm-to-mp3
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python app.py
```

命令行入口也可以直接从源码运行：

```powershell
.\.venv\Scripts\python ncm_converter.py "歌曲.ncm" --format mp3 --output-dir "音频输出"
```

## 构建 Windows 程序

```powershell
.\.venv\Scripts\python build.py
```

`build.py` 使用 PyInstaller 构建单文件程序，并内置 FFmpeg、图标和第三方许可证。输出文件为项目根目录下的 `NCM转MP3.exe`，中间文件位于 `.build`。

## 项目结构

```text
app.py                 桌面界面、拖放和批量任务
ncm_converter.py       NCM、QQ 音乐和普通音频转换及命令行入口
qmc_decoder.py         QMC v1/v2 封装解析和解密
qq_ekey.py             本机 QQ 音乐登录状态读取和官方接口取钥
key_store.py           DPAPI 保护的本地 EKey 密钥库
build.py               PyInstaller 打包脚本
docs/app-screenshot.png README 中的真实界面截图
docs/OPTIMIZATION_GUIDE.md 优化与问题修复指南
app.ico                应用图标
requirements.txt       固定版本的 Python 依赖
QMC_LICENSE.txt        QMC 解码实现的第三方许可证
QMUNLOCK_LICENSE.txt   自动取钥实现的第三方许可证
```

## 优化与问题修复指南

开发者可以在[《优化与问题修复指南》](docs/OPTIMIZATION_GUIDE.md)中查看空白输出目录、自动化测试、FFmpeg 超时与取消、密钥库并发、QMC 流式解密、启动速度和界面体验的具体修改步骤与验收方法。

## 参与贡献

欢迎提交 Issue 或 Pull Request。格式支持问题请注明源文件扩展名、音乐客户端版本、完整错误信息，以及文件是否具有内嵌密钥。不要公开个人 EKey、登录凭据或其他隐私数据。

## 许可证与致谢

本项目主代码以 [MIT License](LICENSE) 发布。

QMC 解码实现适配自 [Afle520/music-geshizhuanhuan](https://github.com/Afle520/music-geshizhuanhuan)，许可证见 [`QMC_LICENSE.txt`](QMC_LICENSE.txt)。自动取钥流程适配自 [mary20050520/qmunlock](https://github.com/mary20050520/qmunlock)，许可证见 [`QMUNLOCK_LICENSE.txt`](QMUNLOCK_LICENSE.txt)。项目还使用了 FFmpeg、PyCryptodome、Mutagen、imageio-ffmpeg、tkinterdnd2、PyInstaller 和 Pillow，感谢这些开源项目及其维护者。

请遵守所在地区的法律及音乐平台服务条款。
