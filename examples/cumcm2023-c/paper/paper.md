# 2023年蔬菜类商品的自动定价与补货决策

## 摘要

本文研究蔬菜品类之间的关联关系，以及面向短期经营的定价与补货决策。问题一以净销量为基础，在日粒度上计算品类的 Spearman 相关、季节调整后的残差相关和滞后相关，并用周粒度结果进行稳健性参考。结果表明，原始相关与季节调整相关均存在较明显的共同变化，但不能直接解释为替代、互补或因果关系。

问题二采用“已验证的需求基线加成本加成定价”作为最终方案。需求预测使用相同星期的近期历史销量，补货量根据品类损耗率进行调整；批发成本改为近期各单品销量加权的成本，价格采用近一段窗口的实际加成率。价格需求回归与约束优化作为二号方案情景分析。留出验证、价格边界检查和成本口径重跑结果均已登记。最终方案在预测周的总补货量为 {{ev:q2.final.total_restock}} 千克，预测收益为 {{ev:q2.final.total_profit}} 元。数值仍受缺货、库存、价格内生性和成本聚合方式影响。

## 一、问题重述与分析

题目要求根据历史销售、商品分类、批发成本和损耗信息，识别蔬菜品类之间的销量关联，并为预测期给出各品类的补货量和售价。本文只处理问题一和问题二。问题一关注关联结构，问题二把需求预测、损耗和成本加成结合为可执行方案。

销售记录中同时存在销售与退货，因此本文以销售量减退货量形成净销量。附件中存在无流水日期，问题一不把这些日期直接当成零销量。包装商品保留在数据中，并把包装口径可能造成的单位混杂列为局限。

## 二、模型假设与符号

假设如下：

（1）同一品类的日成交均价可以代表该品类当天的执行价格。

（2）短期内，近期相同星期的需求模式可以作为需求基线。

（3）损耗率在预测窗口内保持为附件给出的品类平均水平。

（4）近期各单品销量可以作为品类成本加权的权重。

（5）成本加成定价中的加成率使用近期实际销售与批发成本计算得到的加权结果。

记品类为 c，日期为 t，净销量为 Q，成交均价为 P，批发成本为 C，补货量为 R，损耗率为 L，加成率为 M。最终方案中，需求预测为 \(\widehat Q_{c,t}\)，补货量为

\[
R_{c,t}=\frac{\widehat Q_{c,t}}{1-L_c},
\]

定价为

\[
P_{c,t}=C_c(1+M_c).
\]

## 三、问题一：品类销量关联

### 3.1 数据处理

首先按商品编码连接商品分类，再按日期和品类汇总净销量。问题一使用日粒度作为主分析粒度，周粒度用于稳健性比较。缺失流水日期保留为空缺状态，不把“无销售记录”解释成“确定没有需求”。

### 3.2 相关分析

对品类日净销量计算 Spearman 相关系数。原始相关中，花叶类与辣椒类的系数为 {{ev:q1.category.raw_leafy_pepper.spearman}}，花叶类与食用菌的系数为 {{ev:q1.category.raw_leafy_mushroom.spearman}}。为减少季节共同波动的影响，进一步对序列进行季节调整，并计算残差相关。辣椒类与食用菌的调整后相关为 {{ev:q1.category.adjusted_pepper_mushroom.corr}}，茄类与花菜类的调整后相关为 {{ev:q1.category.adjusted_eggplant_flower.corr}}。

这些结果只能说明品类在样本期内存在共同变化，不能直接判定替代、互补或因果关系。单品中相关系数为一的配对不进入论文结论，因为稀疏记录、共同上架和有效样本过少都可能制造极端相关。

![问题一品类分布](../figures/q1_category_distributions.png)

图一展示各品类日销量分布，用于观察品类规模、离散程度和异常值。

![问题一品类相关热图](../figures/q1_category_correlation_heatmaps.png)

图二展示原始相关和季节调整后的相关结构。

![问题一单品调整后相关](../figures/q1_top_item_adjusted_heatmap.png)

图三只展示经过筛选的单品关联结果，不把相关系数为一的配对作为论文结论。

### 3.3 问题一结果

各品类在样本期的净销量总量分别由证据链登记。花叶类为 {{ev:q1.category.leafy.total_net_kg}} 千克，辣椒类为 {{ev:q1.category.pepper.total_net_kg}} 千克，食用菌为 {{ev:q1.category.mushroom.total_net_kg}} 千克，花菜类为 {{ev:q1.category.flower.total_net_kg}} 千克，水生根茎类为 {{ev:q1.category.water_root.total_net_kg}} 千克，茄类为 {{ev:q1.category.eggplant.total_net_kg}} 千克。样本目录包含 {{ev:q1.data.catalog_items}} 个单品，实际出现 {{ev:q1.data.active_items}} 个单品；自然日数量、有效流水日数量和缺失日期数量均以证据链登记值为准。

## 四、问题二：定价与补货

### 4.1 需求基线

对每个品类，取预测日前若干个相同星期的历史净销量，计算近期均值作为需求预测。该方法保留了星期效应，且对价格和成本的外推较少。补货量按损耗率放大，得到最终方案的补货量。

### 4.2 销量加权成本与成本加成定价

对品类 c 的每个单品 i，先在近期窗口内计算单品批发成本，再以该单品同期销量作为权重，得到品类成本：

\[
C_c=\frac{\sum_i W_{i}C_i}{\sum_i W_i}.
\]

实际加成率由同期销售收入减去加权采购成本后除以加权采购成本得到。最终定价不采用未经验证的 2B 优化价格，而是采用成本加成价格。各品类最终方案的七日补货量、销量加权成本、加成率、价格和预测收益均记录在结果文件中。

| 品类 | 七日补货量 | 加权成本 | 实际加成率 | 最终价格 | 预测收益 |
|---|---:|---:|---:|---:|---:|
| 水生根茎类 | {{ev:q2.final.water_root.restock_7d}} | {{ev:q2.final.water_root.cost}} | {{ev:q2.final.water_root.markup}} | {{ev:q2.final.water_root.price}} | {{ev:q2.final.water_root.profit_7d}} |
| 花叶类 | {{ev:q2.final.leafy.restock_7d}} | {{ev:q2.final.leafy.cost}} | {{ev:q2.final.leafy.markup}} | {{ev:q2.final.leafy.price}} | {{ev:q2.final.leafy.profit_7d}} |
| 花菜类 | {{ev:q2.final.flower.restock_7d}} | {{ev:q2.final.flower.cost}} | {{ev:q2.final.flower.markup}} | {{ev:q2.final.flower.price}} | {{ev:q2.final.flower.profit_7d}} |
| 茄类 | {{ev:q2.final.eggplant.restock_7d}} | {{ev:q2.final.eggplant.cost}} | {{ev:q2.final.eggplant.markup}} | {{ev:q2.final.eggplant.price}} | {{ev:q2.final.eggplant.profit_7d}} |
| 辣椒类 | {{ev:q2.final.pepper.restock_7d}} | {{ev:q2.final.pepper.cost}} | {{ev:q2.final.pepper.markup}} | {{ev:q2.final.pepper.price}} | {{ev:q2.final.pepper.profit_7d}} |
| 食用菌 | {{ev:q2.final.mushroom.restock_7d}} | {{ev:q2.final.mushroom.cost}} | {{ev:q2.final.mushroom.markup}} | {{ev:q2.final.mushroom.price}} | {{ev:q2.final.mushroom.profit_7d}} |

最终方案七日总补货量为 {{ev:q2.final.total_restock}} 千克，预测收益为 {{ev:q2.final.total_profit}} 元。重算后，辣椒类和食用菌的最终方案收益均不再为负，说明销量加权成本比简单品类成本平均更接近销售组合。

### 4.3 2B 情景分析

2B 使用含价格、折扣比例、成本、趋势、季节和星期变量的品类需求回归，并在近期价格区间内进行网格搜索。根据预先确定的决策，2B 不承担最终补货决策，只作为情景分析写入论文。原始口径下，2B 留出验证不优于 2A，且茄类价格系数为正，因此原先得到的高收益倍数不作为结论。成本口径修订后的重跑结果单独保存，用来观察成本定义对回归的影响。

重跑后的 2B 情景预测收益为 {{ev:q2.scenario.total_2b_profit}} 元，仍不作为最终收益结论。2B 的价格搜索结果在全部品类日组合中触及百分之百的搜索上界，触及次数为 {{ev:q2.scenario.price_upper_hit_days}}。这说明模型倾向于继续提高价格，当前所谓最优价格受到一百三十个百分点上界的限制，不能解释为稳定的内部最优价格。

![问题二留出验证](../figures/q2_validation_comparison.png)

图四比较 2A 与 2B 的留出期需求预测。

![问题二最终方案与情景方案补货量](../figures/q2_restock_baseline_vs_optimized.png)

图五比较最终方案和 2B 情景方案的七日累计补货量。

## 五、模型检验

留出期检验采用预测期之前的一段连续日期。原始模型口径下，2B 的 RMSE 为 {{ev:q2.validation.rmse_2b}} 千克，2A 的 RMSE 为 {{ev:q2.validation.rmse_2a}} 千克；2B 的 MAE 为 {{ev:q2.validation.mae_2b}} 千克，2A 的 MAE 为 {{ev:q2.validation.mae_2a}} 千克。按照已确认的模型选择，最终方案坚持采用 2A 需求预测，2B 仅用于情景分析。

成本敏感性分析把简单品类平均成本改为近期各单品销量加权成本。该处理使辣椒类和食用菌的最终方案收益由负转正，但也会改变 2B 回归的成本系数和验证表现。因此，成本加权结果支持最终方案的经营解释，却不能单独证明 2B 的价格需求关系已经稳定。

## 六、局限与改进

第一，销售价格存在内生性。价格可能由库存、品相、客流和预期需求共同决定，回归系数不一定是因果价格弹性。第二，附件缺少完整采购量和库存信息，成本加权只能使用近期销售量近似采购权重。第三，缺货、未上架和无销售记录无法完全区分。第四，包装商品的计量单位可能与散装商品存在口径差异。第五，模型没有显式处理期初库存、跨日库存、缺货损失和剩余商品处置。第六，2B 价格全部触及搜索上界，说明其价格情景受区间约束，且无法支持把情景收益作为最终经营结论。

后续可加入库存状态、天气、客流、促销和单品层面的层级模型，并用滚动窗口和多周留出检验代替单一留出期。

## 七、结果文件

问题一结果来自 `results/q1_*` 和 `figures/q1_*`。问题二最终方案来自 `results/q2_plan_2023-07-01_07.csv`，成本与加成结果来自同一文件，2B 情景价格边界来自 `results/q2_boundary_check.csv`，验证结果来自 `results/q2_validation_daily.csv`。所有进入本文的数值和图均已登记在证据链中。
