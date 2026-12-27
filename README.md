# 审稿清单 · ReviewDesk

Windows 上的 QQ 邮箱审稿助手。将审稿邀请、同意接审、催审、延期及完成回执合并成清单，按截止时间排列。支持中文和英文通知，识别逻辑完全在本机运行。

**本仓库只包含通用程序和虚构测试用例。首次运行时没有预置账号、授权码或邮件。**

![未登录时的界面](docs/start.png)

## 第一次使用

1. 打开 [QQ 邮箱网页版](https://mail.qq.com/)，在账号设置中找到 IMAP 相关服务，按提示生成客户端授权码。[腾讯的 QQ 邮箱接入说明](https://hiflow.tencent.com/document/applications/qq-mail/)介绍了授权码与邮箱密码的区别。
2. 在本机窗口输入 QQ 号或完整邮箱地址，以及客户端授权码。默认不保存登录信息。
3. 选择收件箱范围和刷新间隔，点击 **只读连接并查询**。默认查询最近 180 天，每 10 分钟刷新一次。
4. 点击顶部分类切换列表。双击一行查看通知时间线和截止时间原文。可以在本次会话内纠正状态和期限。纠正不会操作邮箱或期刊系统。
5. 选择 **最小化到托盘** 可在程序运行期间继续检查。关闭窗口会退出程序。**退出登录** 会清除程序保存的本机授权信息。

如要彻底吊销已生成的授权码，请在 QQ 邮箱的授权管理中操作。不要把真实邮件、授权码、稿件信息或包含这些内容的截图放进公开议题。

## 数字如何统计

| 分类 | 识别依据 |
| --- | --- |
| 待提交 | 发现接审确认或明确的催审通知，未找到后续完成或撤销通知 |
| 待答复 | 收到邀请，尚未识别到接审确认。此处显示邀请回复期限 |
| 待核对 | 状态有冲突、无法可靠关联稿号等，单独列出 |
| 已结束 | 识别到完成、拒绝、取消或撤回通知 |

同一稿号的多次提醒会合并，返修轮次保留独立标识。明确时区的时刻会换算为北京时间，纯日期保持原样。未给出年份或按天数推算的期限会标注“推算”。有歧义的日期需人工核对。

清单仅依据 IMAP 可见范围内的收件箱通知推断。期刊未发回执、通知被移动、历史范围受限、模板不常见等情况都可能影响结果。是否已提交和最终期限以期刊审稿系统为准。

## 隐私和访问范围

- 仅连接 `imap.qq.com:993`，使用 TLS 并验证服务器证书和主机名。邮件连接使用只读 `EXAMINE INBOX`、`UID SEARCH` 和 `UID FETCH`，通过 `BODY.PEEK` 读取所需内容。[IMAP 规范](https://www.rfc-editor.org/rfc/rfc3501.html#section-6.3.2)说明了只读打开的行为。
- 先筛选指定范围内的邮件头。对疑似相关通知，根据 MIME 结构读取纯文本或 HTML 文本片段，每封上限 128 KiB。跳过附件，不渲染网页、不请求远程图片、不自动点击邮件链接。
- 不使用 SMTP、不自动接受或拒绝审稿、不连接期刊网站、不调用任何云端模型。客户端授权码本身可能具有比程序更多的权限，请妥善保管。
- 邮件和识别结果保留在运行内存中，退出后不保存。勾选“使用 Windows 账户加密保存登录信息”后，仅将账号及授权码用 [Windows DPAPI](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) 按当前用户加密后保存到 `%LOCALAPPDATA%\ReviewDeskQQ\account.dpapi`。下次运行自动连接。
- 请仅在有权使用第三方邮件客户端的邮箱上运行，并遵守所在单位和期刊的保密要求。

## 从源码运行

Windows 10/11，使用 64 位 Python 3.14。在仓库根目录用 PowerShell 执行以下命令。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src\review_desk.py
```

仅运行离线测试，无需账号或网络。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

如需单文件桌面版，在本机打包。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name ReviewDesk --noupx --icon src\reviewdesk.ico --collect-data tzdata src\review_desk.py
```

生成的入口为 `dist\ReviewDesk.exe`。如果重新分发打包后的程序，请遵循 Python、Qt for Python 等依赖各自的许可要求。
