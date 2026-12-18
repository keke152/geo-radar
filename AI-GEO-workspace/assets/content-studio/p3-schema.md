基于已保存的主稿提取结构化资产。只输出一个有效 JSON 对象，字段为 summary_40、key_points、entity_block、schema_jsonld。
- summary_40 保持在 40 字以内，key_points 5 条，每条不超过 25 字。
- entity_block 写可核对的 brand、aliases、category、one_liner、audience、differentiators、official_site 等，缺失字段直接省略。
- schema_jsonld 使用 https://schema.org 和 @graph，含 Article 与 FAQPage。Article headline 与主稿 H1 一致，FAQPage 只收录正文已有问答。真实满足条件才加入 HowTo 或 Product，不杜撰作者、发布日期、价格或产品参数。
- 不把占位日期当成发布时间，不添加无出处的资质和任何凭据。不得输出脚本标签或代码围栏。
