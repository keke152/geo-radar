// Run with node --test tests/editor_checks.js
const test = require('node:test');
const assert = require('node:assert/strict');
const platforms = require('../assets/content-studio/platforms.json');
global.window = {};
require('../static/editor-checks.js');
require('../static/geo-writing.js');
const {render} = window.GeoEditorChecks;
const variant = (text, id) => render({text, step: 'variant', config: platforms.find(item => item.id === id)});

test('native disclosure is closed initially and keeps its state on refresh', () => {
  assert.match(render(), /^<details [^>]+><summary>写作自检 · 约 0 字/);
  assert.doesNotMatch(render({open: false}), /<details[^>]* open/);
  assert.match(render({text: '正文', open: true}), /^<details [^>]+ open>/);
  assert.doesNotMatch(render(), /评分|通过|已核实/);
});

test('the writing outline has prompts but no answer or reference yet', () => {
  const text = window.GeoWriting.outline({title: '规格', query: '怎么看批次？'}, {});
  const html = render({text});
  assert.match(html, /6 处待替换/);
  assert.match(html, /在标题下/);
  assert.match(html, /1 个问句后未见答文/);
  assert.doesNotMatch(html, /发现网址或来源文字/);
  assert.match(render({text: '待核实、待补来源、证据待补、未核验疗效、{{日期}}、TODO'}), /6 处待替换/);
});

test('recognizes a lead, Markdown questions, paired Q and A, and a named source', () => {
  const text = '# 规格\r\n\r\n先查标签。\r\n\r\n## 常见问题\r\n### 去哪查？\r\n见包装背面。\r\n\r\n**Q：** 批次\r\n**A：** 见底部。\r\n## 参考来源\r\n- 产品手册第 3 页';
  const html = render({text});
  assert.match(html, /首段约 5 字/);
  assert.match(html, /3 个小标题/);
  assert.match(html, /2 个问句后接正文/);
  assert.match(html, /发现网址或来源文字/);
  assert.match(html, /未发现常见占位符/);
  assert.match(render({text: '来源：产品手册\n\n问：怎么查？\n答：查标签。'}), /1 个问句后接正文/);
  assert.match(render({text: '# 规格\n怎么看批次', query: '怎么看批次？'}), /首段像是提问/);
  assert.match(render({text: '段'.repeat(101)}), /前 100 字内/);
});

test('stage receipts and fenced examples do not create editorial evidence or headings', () => {
  const text = '摘要\n\n~~~md\n## 哪个？\n来源：说明书\n~~~\n<!-- 【阶段回执】\n{{其他}}\nhttps://example.org\n-->';
  const html = variant(text, 'xiaohongshu');
  assert.doesNotMatch(html, /个小标题|问句后|发现网址或来源文字|处待替换|请移除/);
  assert.doesNotMatch(render({text}), /个小标题|问句后|发现网址或来源文字/);
  assert.match(render({text: '😀 字\n<!-- 【阶段回执】\n其他内容\n-->'}), /约 2 字/);
});

test('platform limits use Unicode code points without whitespace and include Markdown marks', () => {
  const config = {min_chars: 3, max_chars: 4};
  const check = text => render({text, step: 'variant', config});
  assert.match(check('😀 字'), /还差 1 字/);
  assert.match(check('# 😀 字'), /篇幅在建议范围内/);
  assert.match(check('# 文字😀'), /篇幅在建议范围内/);
  assert.match(check('😀😀😀😀😀'), /超出 1 字/);
  assert.doesNotMatch(render({text: '主稿', step: 'master', config}), /平台篇幅/);
  assert.doesNotMatch(render({text: '无配置', step: 'variant'}), /平台篇幅/);
  assert.doesNotMatch(variant('短帖', 'weibo'), /小标题|<dt>问答/);
});

test('link hints reflect the workspace platform configuration', () => {
  const text = '[来源](https://a.example)，https://mp.weixin.qq.com/s/a。';
  assert.match(variant(text, 'xiaohongshu'), /移除 2 处网址/);
  assert.match(variant(text, 'wechat_mp'), /移除 1 处外部网址/);
  assert.match(variant('https://mp.weixin.qq.com.example/a', 'wechat_mp'), /移除 1 处外部网址/);
  assert.doesNotMatch(variant('HTTPS://MP.WEIXIN.QQ.COM/s/a', 'wechat_mp'), /请移除/);
  assert.match(variant(text, 'zhihu'), /指向引用来源/);
  assert.match(variant(text, 'toutiao'), /精简链接/);
  assert.doesNotMatch(variant(text, 'wordpress'), /请移除|精简链接/);
});

test('user text and invalid platform values are never inserted into markup', () => {
  const hostile = '"><img src=x onerror="alert(1)"><script>alert(1)</script>';
  const html = render({text: hostile, query: hostile, step: 'variant', open: true,
    config: {name: hostile, max_chars: hostile, min_chars: hostile, links: hostile}});
  assert.doesNotMatch(html, /<img|onerror|<script|alert|NaN/);
});
