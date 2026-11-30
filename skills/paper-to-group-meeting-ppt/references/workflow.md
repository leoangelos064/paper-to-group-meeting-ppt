# 清单与核验

在任务工作目录维护manifest.json。建议字段如下，实际值来自材料。

- schema_version为2，skill_version为4.2，layout_config_version为18。
- structure_mode为fixed或adaptive，expected_total_slides为实际规划页数。
- inputs记录path、role及sha256。primary为论文，editable_source为要修改的PPT，design_reference为版式参考。
- paper记录title、authors、affiliations、journal、year、doi。
- pages逐页记录page、role、title、figure_ids、block_ids、estimated_seconds。role包括cover、outline、background、methods、result、limitations、summary、detail、backup。总结和讨论合页可用limitations角色并记录synthesis块。
- figures记录id、source、caption_original、guide_block_id、condition_block_id、panels、asset与裁切坐标。
- blocks记录id、page、source、evidence、draft、humanized、final、edit_status和edit_reason。局限或讨论额外记录claim_type，区分author_limitation和presenter_discussion。
- design记录basis、font_roles和layout_rationale。basis可为standalone（内置设计方法）或reference（当次指定样式参照）。contextual_assets记录id、page、source_url、asset、purpose及attribution。每页记录layout_family和visual_purpose。
- actual_fonts、layout_overrides及exceptions记录字体替代、字号和布局取舍及待确认项。font_audit按font-workflow.md记录参考字体识别、获取尝试、下载来源与许可、安装及渲染结果。
- review分别记录science、visual、design和structural的实际状态。

固定模式要求全部正文主图与N+5页。自适应模式按pages验证总页数及全部figure覆盖，可用figure_id:panel记录局部放大。技术路线阶段数、背景和不足块数量按实际规划验证。

## 对象命名

学术描述为block:<ID>，中文图解可使用block:C1等，也可由实际局部解释、原生标注或结论承担；条件说明可使用block:K1等。每块对应一个文本框，原生表格可由清单中的object_name显式映射。主图为figure:Fig.1或figure:Fig.1:a。封面署名与日期为presenter及date。正文页出处source-footer，页码page-number。结果页原文图注写入备注。

## 异常与优先级

论文版本冲突时询问采用哪个版本，并继续可独立处理的页面。图号不连续时检查漏页和补充图，不按最大图号推断N。扫描PDF可OCR辅助，关键数字和公式回看原页。外供图与论文不同时核对版本。

数据和限定忠实、panel完整、轴标与图例可读优先于推荐几何和美观。未提供补充材料时，标明仅核对正文，不声称读过补充表。长图注可转备注，但影响结论的条件必须上屏。新增流程图保留每个节点和连线的来源依据。

## 验收职责

结构脚本核对ZIP/XML、页数、图与块覆盖、原生文字、页码、出处、图解/条件块和备注原文图注，并提示小字号。视觉检查逐页读取实际渲染图。科学核验逐项核对基准、单位、数值、比较及因果。图内栅格小字由目检负责。

封面使用design.cover_mode=paper_header_screenshot_minimal，并以design.cover_allowed_text_names记录允许的原生文字对象（按用户要求可包含supervisor）。执行者检查所有新增数值的基线与情景，记录review.interpretation和review.synthesis，覆盖封面简化、同页去重、结果解读和末页归纳。

每张内容页记录emphasis.claim和emphasis.items，字段按emphasis.md。review.emphasis反映实际渲染中主次及图证关系。

当design.basis为reference时记录reference_pages和design.reference_transfer，每条含reference、method、target_pages、evidence_objects和observable_change。多参考分别建立记录。standalone在layout_rationale和每页视觉计划中记录从论文关系得到的排版选择，在review.design记录实际渲染的核验结论。

每个内容页的corner_summary为正式的一句核心主张，对应原生学术块H<页码>，正文证据可溯源。该字段沿用旧名。独立稿用它记录主标题，有指定版式时可作为右上摘要。主张、图旁说明和底部结论分别承担概括、读图和解释。

备注去重与语义间距见[notes-and-proximity.md](notes-and-proximity.md)；AI概念插图、可编辑箭头和分段形式见[explanatory-visuals.md](explanatory-visuals.md)。

去重模式采用notes_policy.mode=concise_supplements；pages[].notes_paragraphs记录实际备注段落，figures[].notes_owner_page指定图注唯一归属。conceptual_assets记录AI概念插图的source、purpose、limitations与原生标签对象；科学主图仍放figures。spacing_reviews可记录有具体问题页面的相关对象及已目检间距，几何检查仅辅助定位。用户要求多轮时，iteration_review记录每轮参考页、发现、实际改法及目检状态。

视觉主次、已有标题去重、保留已认可表达方式及路线排版精修见visual-hierarchy.md。figures.guide_block_id映射实际提供中文解释的学术块，不要求固定C前缀。删除的重复上屏块保存在retired_blocks，说明原因；caption_policy.retired_display_ids声明不得重新上屏的图题对象，focus_object_names记录实际应被优先注意的对象。

修改旧稿时，在任务或页面层面可用revision_scope区分layout_only与content_or_structure；accepted_elements记录用户认可的原图/图示形式、节点组织和阅读方向，layout_changes记录比例、对齐、间距、字体与强调调整，structural_changes仅记录用户已要求或有具体内容/科学依据的结构变化。该记录供实际前后对照，不能代替用户认可或目检。

本用户风格记录可用pages[].blue_conclusion_objects和native_bullet_objects映射实际对象；蓝色整句主张不由右上摘要替代。cover_identity记录已知值、未知值及是否已询问。

分层与流程计划可记录pages[].section_objects、diagram_choice及content_bottom_in，design.font_roles须区分参考实值与本稿采用值。需保留的结论条先确定占用范围，验证上方内容不进入该区域。

pages[].shared_layer_objects映射实际共有说明对象；inline_headings记录object_name、phrase和size_pt；comparison_fields记录同级字段role、labels及content。仅记录实际使用的页面，不强迫每页嵌套。


## v4.2：明确样式与检查边界

- `design.typography_profile` 为 `standalone`、`reference`、`retained` 或 `custom`，含义见layout.md。它与 `design.basis` 分工：前者选择字号配置，后者说明构图依据。
- 本用户内容页默认 `conclusion_required=true`，`conclusion_style=blue_band_white_text`，`blue_conclusion_objects` 映射实际白字结论，背景仍命名为 `conclusion-band:<块ID>`。只有用户明确改样式时才设为false，并在 `conclusion_exception_reason` 记录当次依据。封面、提纲及备份页不强制加条。去重不构成删条理由。
- 学术文字块默认一块对应一原生文本框；v4.2按保留大小写、数字及标点的完整文本核对，忽略排版空白。原生表格中一个块仅对应部分单元格时，记录其 `object_name`，由人工另核对目标单元格；不能声称已逐格验证。
- 每个块只能归属其 `page` 声明的页面；图号、块ID和页面引用须一致。图内panel覆盖需要实际目检，现有结构脚本只检查图像对象，不证明panel像素完整。
- 结果主张可用 `evidence_locator` 指向页码/图号/panel/行列，用 `claim_type` 区分实测、模型结果与讨论；对关键数字同步核对指标、单位、对象、基线、情景和方向。只给出一句结论而没有读图依据时，应补局部解读，而非仅换字体。
- `review` 分别记录科学、文字、结构、逐页视觉及目标应用检查；未做的保留 `not_performed`。结构脚本不会根据版本字符串“自动免检”，新版本继续继承已有检查。机器检查不能认定视觉通过，也不能替代原论文核对。
