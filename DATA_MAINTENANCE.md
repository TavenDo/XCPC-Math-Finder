# XCPC 数据维护说明

## 数据模型
- recent_xcpc_contests.json：一条记录对应一场比赛，id 稳定，year/series/location/type 描述赛事。本地旧数据未明确赛制的 type 为 unspecified，不能据此判断是邀请赛还是区域赛。
- sources：每场赛事可含多个平台入口；source.id 根据平台真实比赛 ID 生成，与查询参数无关，原链接完整保留。legacy_ids 用于兼容旧浏览器进度。
- math_problems.json：保留题目 ID、标签、链接及原字段，新增 contest_id（不属于收录比赛时为 null）、多维 tags 和 collection_status；详见下方题库结构。不更改历史打卡或思维路径的题目 ID。
- contest_review.json：疑似重合项、抓取候选、已知源的观察信息。match_status=provisional 表示仅基于旧简称的临时关联，需要核对题表/日期/赛事类型，不能视为已证实。

## 收录规则
仅中国国内 ICPC/CCPC 省市级赛事、邀请赛、区域赛。现有简写国内站点暂保留；网络预选、世界总决赛、EC-Final、CCPC 总决赛、女生赛、高职赛不收录。duration=-1 的历史条目全部清除，但若以后通过可信来源重新找到符合范围的真实赛事，可人工审核恢复。

## 比赛维护（目前采用人工录入）
以后使用 AddContestGUI.py 手动新增比赛；自动采集脚本只作为可选工具，不会自动执行。正式比赛记录仍允许多个 OJ 来源。

## 可选的增量采集
1. 安装依赖：python -m pip install -r requirements.txt
2. python Getter.py --dry-run（可先预览），python Getter.py（写入审核队列）。
3. python ReviewContests.py list
4. 通过赛事全名、举办时间、题号和题名列表核对：
   - 同一赛事：python ReviewContests.py approve QOJ_1234 --merge CF_123456
   - 新赛事：python ReviewContests.py approve QOJ_1234 --type invitational --location 西安
   - 非目标或错误：python ReviewContests.py reject QOJ_1234
5. 旧数据临时合并的比赛：核对后运行 python ReviewContests.py confirm <赛事ID> --type regional；若发现是两场比赛，用 python ReviewContests.py split <赛事ID> 拆开。拆分后需自行确认曾按合并记录完成的比赛状态。
6. 候选来源首次审核后再进入正式库。抓取失败不删除任何已收录赛事。
7. 每次赛事更新后核对官方赛程和跨平台列表，不要只依赖 OJ 搜索。

## 提高覆盖率的来源
- Codeforces Gym API: https://codeforces.com/api/contest.list?gym=true
- QOJ contests: https://qoj.ac/contests
- 近年国内竞赛补题索引（第三方，需核验）：https://github.com/Miaotofu01/xcpc-archive
- 早期历史索引（第三方，需核验）：https://codeforces.com/topic/84964/en18
- 下一阶段：官方 ICPC/CCPC 赛程建立逐年赛事名录，并增加牛客、洛谷等 OJ 入口采集适配器。以名录检查“有比赛无链接”，而非以链接判断“比赛已齐全”。

当前采集器仅自动获取 Codeforces 和 QOJ，QOJ 登录、页面布局变化或未公开比赛都会造成漏项。不能保证全量覆盖。旧简称冲突仍待逐项人工核验；不要仅凭相同年、城市、系列自动判断同一赛事。

## 数学题库字段与维护约定

- id：内部稳定 ID，绝不能因题名、标签、难度或比赛链接改变而重新生成；浏览器做题记录、Math_work.json、daily_checkin.json 均引用它。
- source_key：同一平台题目的标准化标识，用于录入查重。例 Codeforces:gym:106565:K。历史 ID 有误时保留它，仅修正 source_key。同一赛事在不同 OJ 的题号不一定一致，所以不自动跨平台合并题目。
- contest_id：关联正式赛事，非 XCPC 题目或未收录比赛时允许 null。
- contest_url / problem_url：比赛入口与直接题目入口分离。CF/Gym、洛谷的路径可由现有数据推导；QOJ 的实际题目编号未知时保留 null，页面使用比赛入口。人工填写的直达链接优先。
- title / platform_rating / recommendation / added_at：题名、平台原始 rating、人工推荐度（1–5）、首次录入日期。历史信息未知时为 null，不补造值。
- category / subcategory：主目录、主分组，保留原题单的浏览和隐藏标签行为。
- tags：对象，knowledge（知识点）、algorithms（算法工具）、thinking（思维方法）、other（尚未分类的标签）。每个维度为字符串数组，支持多个标签。旧单一标签按已知映射自动迁移，未经阅读题面/题解不补造额外标签。
- difficulty：个人主观难度 Template / Easy / Medium / Hard，与平台 rating 分开。
- collection_status：approved（正式题单）、candidate（候选）、archived（归档）。数学题单、首页统计和随机抽题只使用 approved；历史打卡和思维路径保留所有题目的引用。
- status：兼容旧字段，不作为训练进度依据；实际做题进度仍由 LocalStorage 的 math_done_records 管理。
- Math_work.json：继续按稳定题目 ID 存储思维路径原文，后续可以独立扩展为关键观察、突破口、推导与可迁移结论。
- AddMathProblem.py：现可选填题名、题目链接、三个维度标签、推荐度及收录状态。空缺时按已知信息补全；未识别的主标签进入 other，非已知标签请手动指定维度。
- problem_catalog.py：提供统一规范化与同平台去重逻辑；直接运行可对已有题目补齐字段，不改变原 ID。

候选题暂不需要自动抓取；在 JSON 中人工审核后把 collection_status 改成 approved 即可进入正式题单。跨平台重复题与题解内容应以人工核验为准。
