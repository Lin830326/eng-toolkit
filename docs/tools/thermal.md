# Heat transfer calculations (`thermal`)

[All domains (English)](../../README.md#domains) · [全部領域（繁體中文）](../../README.zh-TW.md#領域與工具)

## `thermal_conduction`、`thermal_exchanger`、`thermal_fin`、`thermal_transient`、`thermal_radiation`、`thermal_convection`
傳熱教科書封閉解（純 Python，不呼叫外部程式；流體物性由使用者輸入，沒有內建物性表）。`conduction`：平壁／圓管／球殼多層串聯加兩側對流膜與接觸熱阻，回傳總熱阻、熱流、UA、U、各界面溫度與臨界絕熱半徑；`exchanger`：順流、逆流、交叉流（雙未混合或一側混合）、單殼程管殼式的 ε-NTU 與 LMTD，可核算（給 UA 求出口溫度）或設計（給負荷求 UA／面積），溫度交叉與不可能的負荷會警告或拒絕；`fin`：矩形與針狀肋片四種端部條件、效率、有效度、肋片陣列總表面效率；`transient`：集總熱容（含 Biot 檢查；可加恆定 `heat_input`，用 `times` 或 `t_end` 加 `points` 一次回整條 T(t) 表 `temperature_vs_time.csv`，時間欄為秒）、平板／長圓柱／圓球單項級數（含 Fourier 檢查）、半無限體（erf／erfc、接觸溫度）；`radiation`：兩平行板、同心圓柱／球、小物體在大空腔的灰體輻射交換與 N 層遮熱板；`convection`：內流（層流常數、Dittus-Boelter、Gnielinski）、外流（平板、Churchill-Bernstein、圓球）、自然對流（Churchill-Chu；`natural_channel` 為散熱片肋片間距的 Elenbaas／Bar-Cohen-Rohsenow 通道式，回 h 與最佳間距，`length` 是氣流流過的長度而不是肋片高度；`natural_horizontal_plate` 為水平板的 McAdams 式）的 Nu 與 h，超出相關式適用範圍會警告。所有溫度輸入為絕對溫度（`degC`、`K`、`degF`），差值單位會被拒絕。

```json
{"geometry": "plane", "layers": "200 mm @ 0.72 W/(m*K); 100 mm @ 0.04 W/(m*K); 20 mm @ 0.5 W/(m*K)", "temperature_inner": "20 degC", "temperature_outer": "-5 degC", "h_inner": "8 W/(m^2*K)", "h_outer": "25 W/(m^2*K)", "area": "10 m^2"}
```
→ `thermal_conduction`：`heat_rate ≈ 83.8 W`、`total_resistance ≈ 0.298 K/W`。各公式、適用範圍與未涵蓋項目見 [docs/thermal/design.md](../thermal/design.md)。

### `thermal_convection` 第 4 輪新增

* `correlation: natural_horizontal_plate`（水平板自然對流，McAdams）：`length` 與 `plate_width` 是長方形的兩邊，特徵長度 `L = A/P`（面積除以周長）；`facing` 是**熱面**朝 `up` 或 `down`（表面比空氣冷時，結果反向，`data.facing_used` 會寫出用了哪一式）。熱面朝上：`Nu = 0.54 Ra^(1/4)`（1e4 < Ra ≤ 1e7）、`Nu = 0.15 Ra^(1/3)`（1e7 < Ra < 1e11）；熱面朝下：`Nu = 0.27 Ra^(1/4)`（1e5 < Ra < 1e10）。Ra 超出所用式的範圍時警告。回傳 `characteristic_length`、`h`、`data.regime`。範例：150 mm × 100 mm 的頂面、比 20 degC 環境高 20 K、30 degC 空氣：`L` = 30 mm、`Ra` ≈ 4.9e4、`h` ≈ 6.9 W/m²/K（朝上）。
* `emissivity`（0 = 未給）：所有 `natural_*` 結果預設帶警告 `convection only: radiation not included: add thermal_radiation (emissivity of the surface)`；給了發射率，`h` 仍然只是對流係數，另在 `data.radiation_estimate` 回 `h_radiation = e σ (Ts² + Ta²)(Ts + Ta)` 與使用提醒（互相面對的肋片主要對彼此輻射）。強制對流忽略 `emissivity` 並警告。
* `solve_surface_temperature: true`：求「必須散出 `power` 的表面」在自然對流加輻射下的壁溫。引數：`power`（例如 `48 W`）、`faces`（例如 `vertical, 60 mm, 0.0456 m^2; up, 220 mm x 160 mm`：垂直面給高度與面積，水平面給兩邊長，`up`／`down` 是熱面朝向；沒列出的面不散熱，例如貼在桌面的底面；每一項可以在結尾加 `, eps 0.9` 給該面自己的發射率，例如 `vertical, 120 mm, 0.024 m^2, eps 0.9`，`h_radiation` 回面積加權平均，`data.faces` 逐面列 `emissivity` 與 `h_radiation_W_per_m2_K`；超出 0 < e ≤ 1 回 `input.invalid`，沒有預設值又有面沒給 `eps` 回 `input.missing`）、`emissivity`（預設值，先問表面處理；塑膠外殼上的金屬噴塗或電鍍會讓外表面變成金屬，發射率約 0.1～0.3；每一面都自帶 `eps` 時可以不給）、`ambient_temperature`、選填 `property_temperature`（流體物性取在哪個溫度）與 `expansion_coefficient`；此模式不需要 `correlation` 和 `length`。每個面用自己的相關式（垂直面 Churchill-Chu，水平面 McAdams），輻射用線性化係數 `h_rad = e σ (Ts² + Ta²)(Ts + Ta)`，對 `Ts` 的能量平衡用括住根的二分法求解，並檢查殘差（`power_residual`，相對誤差 1e-6，否則回 `numerical.no_convergence`；功率大到壁溫超過 3000 K 回 `input.out_of_range`）。回傳 `surface_temperature`（主值）、`temperature_rise`、`heat_convection`、`heat_radiation`、`convection_share`、`h_convection`、`h_radiation`、`h_total`、`film_temperature`、`total_area`、`power_residual`，`data.faces` 逐面列 Ra、Nu、h 與熱量，`data.solver` 列括號、迭代次數與殘差。物性仍由使用者輸入：薄膜溫度與 `property_temperature` 差超過 10 K 會警告重算。未建模（寫在 `data.assumptions`）：壁內熱擴散（假設壁面等溫）、附近的牆或物體、混合對流、封閉空間內部的空氣。
* 範例：220 × 160 × 60 mm 鑄鋁盒、48 W、40 degC 空氣、底面貼桌面：裸鋁（e = 0.1）壁溫約 108 degC，漆成黑色（e = 0.9）約 81 degC；兩者對流與輻射的比例差很多（輻射佔 11 % 對 52 %），這就是塗漆最便宜的原因。
