# NTU Space Dynamics

面向空间数据中心、轨道仿真和任务分析的可审计 Python 工程。工程覆盖轨道外推、轨道根数转换、坐标系转换、姿态动力学、太阳几何、热功率、太阳光压和对地 Access 分析。

设计原则：

- 公共接口统一使用 SI：长度 `m`、速度 `m/s`、时间 `s`、力矩 `N·m`；
- 角度默认使用 `rad`，带 `degrees=True` 或 `from_degrees()` 的接口可直接使用度；
- 时间必须是带时区的 UTC `datetime`；
- 数值轨道使用 `GCRS`，地固系使用 `ITRS`，SGP4 原生结果明确标记为 `TEME`；
- 模型、数据源、截断阶次和近似均显式配置，不用含义模糊的“ECI 数组”。

## 功能与接口

| 功能 | 主要接口 | 输出/说明 |
|---|---|---|
| Twobody | `TwoBodyPropagator` | 椭圆轨道 Kepler 解析外推，GCRS |
| J2 | `J2Propagator` | 中心引力 + J2，DOP853 数值积分，GCRS |
| SGP4 | `SGP4Propagator` | TLE/OMM 平均根数语义，原生 TEME |
| HPOP | `HighPrecisionPropagator` | EGM2008、日/月三体、阻力、SRP、相对论修正 |
| 高阶地球重力 | `GravityFieldCoefficients`、`SphericalHarmonicGravity` | ICGEM 静态 `gfc`；内置 EGM2008 到 120×120 |
| OE2RV / RV2OE | `oe_to_rv`、`rv_to_oe` | 经典轨道根数与笛卡尔状态互转 |
| ECI2ECEF | `eci_to_ecef`、`ecef_to_eci` | GCRS↔ITRS，包含速度输运项 |
| 通用坐标转换 | `transform_ephemeris` | GCRS、ITRS、TEME 采样轨道互转 |
| 大地坐标 | `geodetic_to_ecef`、`ecef_to_geodetic` | WGS-84 大地坐标↔ECEF |
| YPR2EULER | `ypr_to_euler`、`euler_to_dcm` | 航空 Z-Y-X YPR、任意 Euler 序列、方向余弦矩阵 |
| EULERDYNAMICS | `EulerDynamics` | 四元数运动学 + 刚体 Euler 方程 + 外力矩 |
| SUN POSITION Analytical | `sun_position_analytical` | 低阶解析太阳位置，MOD 或 GCRS |
| SUN POSITION ephemeris | `sun_position_ephemeris` | Astropy 内置星历或本地 JPL kernel |
| SUN BETA ANGLE | `sun_beta_angle` | 有符号太阳轨道面夹角 |
| SUN INTENSITY | `eclipse_fraction`、`sun_intensity` | 本影/半影圆盘遮挡与日距修正 |
| Sun radiation pressure | `sun_radiation_pressure` | 含遮挡的 cannonball SRP 加速度 |
| Power considering thermal | `SolarPanel`、`power_considering_thermal` | 单节点热平衡与温度相关电效率 |
| ACCESS PROPAGATION | `access_propagation` | 外推、视场/地平/距离约束、窗口边界细化 |
| ACCESS INTERPOLATION | `access_interpolation` | 三次 Hermite 状态插值 + Brent 边界求解 |

## 环境要求与安装

- Python 3.10+
- NumPy、SciPy、Astropy、matplotlib、sgp4
- 可选：`jplephem`，用于本地 JPL 星历 kernel

推荐在项目自带虚拟环境中安装：

```powershell
cd E:\MyProject\NTU_Space_Data_Center
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

若构建依赖已安装且运行环境完全离线：

```powershell
.\.venv\Scripts\python.exe -m pip install -e . --no-build-isolation
```

VS Code 的 Python interpreter 选择：

```text
E:\MyProject\NTU_Space_Data_Center\.venv\Scripts\python.exe
```

## 数据契约与公共初始化

以下大部分最小示例复用这组轨道初值。先执行此代码，再执行各功能对应的代码块即可。

```python
from datetime import datetime, timedelta, timezone

import numpy as np

from ntu_space_dynamics import ClassicalElements, OrbitState, oe_to_rv

epoch = datetime(2026, 1, 1, tzinfo=timezone.utc)
elements = ClassicalElements.from_degrees(
    semi_major_axis_m=7_000_000.0,
    eccentricity=0.001,
    inclination_deg=97.5,
    raan_deg=20.0,
    argument_of_periapsis_deg=0.0,
    anomaly_deg=0.0,
    epoch=epoch,
)
position_m, velocity_m_s = oe_to_rv(elements)
initial = OrbitState(epoch, position_m, velocity_m_s, "GCRS")
```

核心数据对象：

- `OrbitState`：单历元位置、速度、参考系；`state.vector` 返回六维状态；
- `Ephemeris`：多历元位置和速度；`ephemeris.state(i)` 返回第 `i` 个 `OrbitState`；
- `ClassicalElements`：半长轴、偏心率、倾角、RAAN、近地点幅角和真近点角；
- `AttitudeEphemeris`：SciPy `xyzw` 四元数和本体角速度；
- `ThermalPowerResult`：温度、电功率和入射功率时间序列；
- `AccessWindow`：单个可见窗口的开始、结束和持续时间；
- `AccessResult`：`AccessWindow` 集合及逐采样时刻的高度角、离轴角、斜距和组合裕量。

## 1. OE2RV 与 RV2OE

`oe_to_rv()` 把椭圆轨道瞬时经典根数转换为惯性位置和速度；`anomaly_rad` 的含义是真近点角。

```python
from ntu_space_dynamics import oe_to_rv, rv_to_oe

position_m, velocity_m_s = oe_to_rv(elements)
recovered = rv_to_oe(
    position_m,
    velocity_m_s,
    epoch=epoch,
)

print(recovered.semi_major_axis_m)
print(recovered.eccentricity)
print(recovered.angles_deg)  # [i, RAAN, argument of periapsis, true anomaly]
```

圆轨道和赤道轨道存在经典根数奇异性。工程采用确定性约定保证 OE→RV→OE→RV 能重建状态，详见 [模型精度与数据契约](docs/model-fidelity.md)。

## 2. Twobody

`TwoBodyPropagator` 使用 Kepler 解析解，适合作为算法基线、单元测试和短时初始化。

```python
from ntu_space_dynamics import TwoBodyPropagator

twobody = TwoBodyPropagator()
two_body_ephemeris = twobody.propagate_grid(
    initial,
    stop=epoch + timedelta(hours=2),
    step_s=60.0,
)

print(two_body_ephemeris.frame)              # GCRS
print(two_body_ephemeris.positions_m.shape)  # (121, 3)
print(two_body_ephemeris.state(-1))
```

也可以显式指定输出时刻：

```python
times = (
    epoch,
    epoch + timedelta(minutes=10),
    epoch + timedelta(minutes=30),
)
two_body_ephemeris = TwoBodyPropagator().propagate(initial, times)
```

## 3. J2

`J2Propagator` 使用中心引力 + J2 和 DOP853 积分，适合分析主要节点漂移和近地点漂移。

```python
from ntu_space_dynamics import J2Propagator

j2 = J2Propagator(
    relative_tolerance=1e-11,
    max_step_s=120.0,
)
j2_ephemeris = j2.propagate_grid(
    initial,
    stop=epoch + timedelta(hours=6),
    step_s=60.0,
)

print(j2_ephemeris.positions_m[-1])
print(j2_ephemeris.velocities_m_s[-1])
```

## 4. SGP4

SGP4 只应用于 TLE/OMM 平均根数。下面使用固定的 Vallado 验证 TLE 演示接口，而不是提供当前卫星预报。

```python
from datetime import datetime, timezone

from ntu_space_dynamics import SGP4Propagator, transform_ephemeris

line1 = "1 00005U 58002B   00179.78495062  .00000023  00000-0  28098-4 0  4753"
line2 = "2 00005  34.2682 348.7242 1859667 331.7664  19.3264 10.82419157413667"

sgp4 = SGP4Propagator(line1, line2)
times = (datetime(2000, 6, 28, tzinfo=timezone.utc),)
teme = sgp4.propagate(times)

print(sgp4.satellite_number)
print(teme.frame)  # TEME
print(teme.positions_m[0])

# 需要与 GCRS/HPOP 比较时必须做真实参考系转换。
gcrs = transform_ephemeris(teme, "GCRS")
itrs = transform_ephemeris(teme, "ITRS")
```

不要把 TEME 数组直接改名为 ECI/GCRS。TLE 应与 SGP4 默认 WGS-72 常数配合使用，其数据时效误差通常远大于数值实现误差。

## 5. HPOP

`HighPrecisionPropagator` 是可组合 Cowell 数值外推器。默认力模型为：

- 中心引力 + EGM2008 70×70；
- 日/月三体引力；
- Schwarzschild 相对论修正；
- 当 `area_to_mass_m2_kg > 0` 时，启用分段指数大气阻力和 cannonball SRP。

```python
from ntu_space_dynamics import HighPrecisionPropagator

hpop = HighPrecisionPropagator(
    gravity_degree=70,
    gravity_order=70,
    area_to_mass_m2_kg=0.012,
    drag_coefficient=2.2,
    reflectivity_coefficient=1.3,
    include_third_body=True,
    include_relativity=True,
    relative_tolerance=1e-11,
    max_step_s=120.0,
)
hpop_ephemeris = hpop.propagate_grid(
    initial,
    stop=epoch + timedelta(hours=3),
    step_s=60.0,
)

print(hpop_ephemeris.positions_m[-1])
```

设 `gravity_degree=None` 可退回原中心引力 + J2 基线：

```python
j2_hpop = HighPrecisionPropagator(
    gravity_degree=None,
    include_third_body=False,
    include_relativity=False,
)
```

`extra_forces` 可接收实现了下列方法的自定义力模型：

```python
class ConstantAcceleration:
    def acceleration(self, elapsed_s, state, epoch):
        return np.array([0.0, 0.0, 1e-8])

custom_hpop = HighPrecisionPropagator(
    extra_forces=(ConstantAcceleration(),),
)
```

## 6. EGM2008 与自定义 GRACE/ICGEM 重力场

`load_builtin_egm2008` 提供完全归一化、tide-free 的内置 EGM2008 系数，随包保留到 120×120；HPOP 默认求和到 70×70。

### 6.1 直接计算地固系非球形引力

```python
from ntu_space_dynamics import (
    SphericalHarmonicGravity,
    load_builtin_egm2008,
)

egm2008 = load_builtin_egm2008(max_degree=120)
gravity = SphericalHarmonicGravity(
    egm2008,
    max_degree=120,
    max_order=120,
)

position_itrs_m = np.array([7_000_000.0, 0.0, 0.0])
noncentral_potential_m2_s2 = gravity.potential_fixed(position_itrs_m)
noncentral_acceleration_m_s2 = gravity.acceleration_fixed(position_itrs_m)

print(egm2008.model_name, egm2008.max_degree, egm2008.tide_system)
print(noncentral_acceleration_m_s2)
```

`SphericalHarmonicGravity` 只返回二阶及以上的非中心项；HPOP 会另外加入与系数文件 GM 一致的中心引力，避免重复计算零阶项。

### 6.2 地球定向缓存

`EarthOrientationCache` 为传播弧段预计算 GCRS→ITRS 旋转，并在节点之间执行 SLERP 插值。

```python
from ntu_space_dynamics import EarthOrientationCache

orientation = EarthOrientationCache(sample_step_s=300.0)
orientation.prepare(epoch, duration_s=3600.0)
gcrs_to_itrs_matrix = orientation.rotation(900.0, epoch).as_matrix()
print(gcrs_to_itrs_matrix)
```

### 6.3 加载外部静态 ICGEM/GRACE 文件

```python
from ntu_space_dynamics import (
    GravityFieldCoefficients,
    HighPrecisionPropagator,
)

gravity_coefficients = GravityFieldCoefficients.from_icgem(
    "GGM05S.gfc",
    max_degree=120,
    max_order=120,
)
grace_hpop = HighPrecisionPropagator(
    gravity_degree=120,
    gravity_order=120,
    gravity_coefficients=gravity_coefficients,
)
```

静态加载器只接受 `gfc` 记录。GRACE 月解或包含 `gfct/trnd/asin/acos` 的时变模型必须先归算到任务历元。系数来源、SHA-256 与引用说明见 [重力数据说明](src/ntu_space_dynamics/data/gravity/README.md)。

## 7. WGS-84 大地坐标与 ECEF

```python
from ntu_space_dynamics import ecef_to_geodetic, geodetic_to_ecef

latitude_rad = np.deg2rad(30.0)
longitude_rad = np.deg2rad(120.0)
ecef_m = geodetic_to_ecef(latitude_rad, longitude_rad, altitude_m=50.0)

latitude, longitude, altitude = ecef_to_geodetic(ecef_m)
print(np.rad2deg([latitude, longitude]), altitude)
```

## 8. ECI2ECEF / ECEF2ECI

这里的 ECI 明确定义为 GCRS，ECEF 明确定义为 ITRS。转换同时处理位置和速度。

```python
from ntu_space_dynamics import ecef_to_eci, eci_to_ecef

state_itrs = eci_to_ecef(initial)
state_gcrs = ecef_to_eci(state_itrs)

print(state_itrs.frame)  # ITRS
print(state_gcrs.frame)  # GCRS
print(np.linalg.norm(state_gcrs.position_m - initial.position_m))
```

多历元轨道使用通用转换：

```python
from ntu_space_dynamics import TwoBodyPropagator, transform_ephemeris

gcrs_ephemeris = TwoBodyPropagator().propagate_grid(
    initial,
    stop=epoch + timedelta(minutes=10),
    step_s=60.0,
)
itrs_ephemeris = transform_ephemeris(gcrs_ephemeris, "ITRS")
recovered_gcrs = transform_ephemeris(itrs_ephemeris, "GCRS")
```

Astropy/ERFA 转换依赖 UT1-UTC、极移和闰秒数据。工程不会在计算中自动联网；精密任务应归档任务使用的 IERS Bulletin A/B 数据。

## 9. YPR2EULER 与方向余弦矩阵

输入 YPR 定义为航空内禀 Z-Y-X。Euler 序列大写表示内禀旋转，小写表示外禀旋转，与 SciPy `Rotation` 保持一致。

```python
from ntu_space_dynamics import euler_to_dcm, ypr_to_euler

xyz_deg = ypr_to_euler(
    yaw=20.0,
    pitch=-10.0,
    roll=5.0,
    output_sequence="XYZ",
    degrees=True,
)
dcm = euler_to_dcm(xyz_deg, sequence="XYZ", degrees=True)

print(xyz_deg)
print(dcm)
```

## 10. EULERDYNAMICS

四元数采用 SciPy `xyzw` 顺序，并表示 body-to-inertial 主动旋转。角速度和力矩在本体系表达。

```python
from ntu_space_dynamics import EulerDynamics

attitude_model = EulerDynamics(
    inertia_kg_m2=[12.0, 15.0, 18.0],
    torque_body_nm=[0.0, 0.0, 0.0],
)
attitude = attitude_model.propagate(
    initial_quaternion_xyzw=[0.0, 0.0, 0.0, 1.0],
    initial_angular_velocity_body_rad_s=[0.001, 0.002, 0.003],
    times_s=np.linspace(0.0, 600.0, 61),
)

print(attitude.quaternions_xyzw[-1])
print(attitude.angular_velocity_body_rad_s[-1])
```

时变外力矩函数签名为 `(time_s, quaternion_xyzw, body_rate_rad_s) -> torque_nm`：

```python
def control_torque(time_s, quaternion_xyzw, body_rate_rad_s):
    return -0.01 * body_rate_rad_s

controlled = EulerDynamics(
    inertia_kg_m2=[12.0, 15.0, 18.0],
    torque_body_nm=control_torque,
)
```

## 11. SUN POSITION Analytical

解析模型原生参考系是日期平赤道/平春分点 `MOD`；默认会转换为可与轨道状态直接配合的 GCRS。

```python
from ntu_space_dynamics import sun_position_analytical

sun_gcrs_m = sun_position_analytical(epoch, frame="GCRS")
sun_mod_m = sun_position_analytical(epoch, frame="MOD")

print(sun_gcrs_m)
print(np.linalg.norm(sun_gcrs_m))
```

## 12. SUN POSITION ephemeris

Astropy `builtin` 星历可离线、确定性运行，返回几何地心到太阳矢量，坐标轴与 GCRS 对齐。

```python
from ntu_space_dynamics import sun_position_ephemeris

sun_m = sun_position_ephemeris(epoch)
print(sun_m)
```

如已安装 `jplephem`，可以传入受控的本地 JPL kernel：

```python
sun_m = sun_position_ephemeris(
    epoch,
    ephemeris=r"D:\ephemeris\de440s.bsp",
)
```

## 13. SUN BETA ANGLE

Beta 角是太阳方向相对轨道平面的有符号夹角。

```python
from ntu_space_dynamics import sun_beta_angle, sun_position_ephemeris

sun_m = sun_position_ephemeris(epoch)
beta_deg = sun_beta_angle(
    initial.position_m,
    initial.velocity_m_s,
    sun_m,
    degrees=True,
)
print(beta_deg)
```

## 14. Eclipse fraction 与 SUN INTENSITY

`eclipse_fraction()` 返回可见太阳圆盘比例：`0` 为全食、`1` 为全照，半影区连续变化。`sun_intensity()` 同时考虑遮挡与航天器到太阳的实际距离。

```python
from ntu_space_dynamics import (
    eclipse_fraction,
    sun_intensity,
    sun_position_ephemeris,
)

sun_m = sun_position_ephemeris(epoch)
illumination = eclipse_fraction(initial.position_m, sun_m)
irradiance_w_m2 = sun_intensity(initial.position_m, sun_m)

print(illumination)
print(irradiance_w_m2)
```

忽略遮挡、只保留日距修正：

```python
irradiance_without_eclipse = sun_intensity(
    initial.position_m,
    sun_m,
    include_eclipse=False,
)
```

## 15. Sun radiation pressure

当前 SRP 为 cannonball 模型，加速度方向背离太阳，并可连续考虑本影/半影。

```python
from ntu_space_dynamics import sun_radiation_pressure

srp_acceleration_m_s2 = sun_radiation_pressure(
    initial.position_m,
    sun_m,
    area_to_mass_m2_kg=0.012,
    reflectivity_coefficient=1.3,
    include_eclipse=True,
)
print(srp_acceleration_m_s2)
```

## 16. Power considering thermal

当前 panel temperature 使用单节点集中参数模型：

\[
P_{\mathrm{incident}} = A I \max(0, \cos\theta)
\]

\[
P_{\mathrm{electric}} = \eta(T)P_{\mathrm{incident}}
\]

\[
C\frac{dT}{dt} = \alpha P_{\mathrm{incident}} - P_{\mathrm{electric}}
- \epsilon\sigma A_{\mathrm{rad}}(T^4-T_{\mathrm{space}}^4)
\]

```python
from ntu_space_dynamics import SolarPanel, power_considering_thermal

times_s = np.linspace(0.0, 1200.0, 41)
panel = SolarPanel(
    area_m2=2.0,
    efficiency_reference=0.30,
    temperature_reference_k=298.15,
    efficiency_temperature_coefficient_per_k=-0.004,
    absorptivity=0.90,
    emissivity=0.85,
    radiating_area_m2=2.0,
    heat_capacity_j_k=5000.0,
)
power = power_considering_thermal(
    times_s=times_s,
    irradiance_w_m2=np.full_like(times_s, 1361.0),
    incidence_cosine=np.ones_like(times_s),
    panel=panel,
    initial_temperature_k=298.15,
)

print(power.temperature_k[-1])
print(power.electrical_power_w[-1])
```

`incidence_cosine` 会截断到 `[0, 1]`，`irradiance_w_m2` 应预先包含遮挡比例。当前模型不包含结构传导、地球红外、反照率、电池或 MPPT 动态。

## 17. ACCESS PROPAGATION

`access_propagation()` 使用 `GroundTarget` 描述固定 WGS-84 目标点、使用 `NadirSensor` 描述固定 VVLH 载荷视场；它先生成轨道，再计算下列约束的交集：

- 目标点最低地平高度角；
- 固定 VVLH 传感器视场；
- 可选最大斜距；
- 地球遮挡。

```python
from ntu_space_dynamics import (
    ClassicalElements,
    GroundTarget,
    NadirSensor,
    OrbitState,
    TwoBodyPropagator,
    access_propagation,
    oe_to_rv,
)

access_elements = ClassicalElements.from_degrees(
    7_000_000.0, 0.001, 45.0, 0.0, 0.0, 0.0, epoch
)
access_position, access_velocity = oe_to_rv(access_elements)
access_initial = OrbitState(epoch, access_position, access_velocity, "GCRS")
target = GroundTarget.from_degrees(
    latitude_deg=0.0,
    longitude_deg=-30.0,
    name="demo target",
)
sensor = NadirSensor.from_degrees(
    half_angle_deg=70.0,
    minimum_elevation_deg=0.0,
)

access = access_propagation(
    TwoBodyPropagator(),
    access_initial,
    target,
    sensor,
    start=epoch,
    stop=epoch + timedelta(hours=2),
    propagation_step_s=120.0,
    scan_step_s=30.0,
    boundary_tolerance_s=0.1,
)

for window in access.windows:
    print(window.start, window.end, window.duration_s)
```

VVLH 约定：`+Z` 指向 nadir，`+Y` 为轨道法向，`+X` 补成右手系；pitch 绕 `+Y`，随后 roll 绕 `+X`。

## 18. ACCESS INTERPOLATION

已有 GCRS 轨道数据时，可直接执行 Access。位置和速度共同约束三次 Hermite 插值。

```python
from ntu_space_dynamics import access_interpolation

coarse_ephemeris = TwoBodyPropagator().propagate_grid(
    access_initial,
    stop=epoch + timedelta(hours=2),
    step_s=120.0,
)
access_from_samples = access_interpolation(
    coarse_ephemeris,
    target,
    sensor,
    scan_step_s=30.0,
    boundary_tolerance_s=0.1,
)

print(len(access_from_samples.windows))
print(np.rad2deg(access_from_samples.elevation_rad).max())
print(access_from_samples.slant_range_m.min())
```

`scan_step_s` 决定能发现的最短事件尺度；`boundary_tolerance_s` 只控制已发现边界的求根精度，不能弥补过粗扫描漏掉的短窗口。

## 完整串联示例

[examples/end_to_end.py](examples/end_to_end.py) 串联了 HPOP、太阳位置、遮挡、Beta 角、热功率、姿态动力学和 Access：

```powershell
.\.venv\Scripts\python.exe .\examples\end_to_end.py
```

脚本同时生成位置、速度、Beta 角、illumination、功率、panel temperature、四元数和本体角速度的 4×2 多面板曲线，默认导出到 `outputs/end_to_end/`，包含 PNG、PDF、SVG 和 TIFF。传播时长、输出步长、重力阶次和输出目录均可配置：

```powershell
.\.venv\Scripts\python.exe .\examples\end_to_end.py `
  --hours 6 --step-s 60 --gravity-degree 70 `
  --output-dir .\outputs\my_forecast
```

## 模型边界

| 模块 | 当前边界 |
|---|---|
| HPOP 重力 | 内置静态 EGM2008 到 120×120；默认 70×70；不含固体潮、海潮、极潮和时变重力 |
| 阻力 | 分段指数大气，不响应 F10.7、F10.7a、Ap/Kp |
| SRP | cannonball，不含复杂几何、自遮挡、地球反照率和红外 |
| 星历 | 默认 Astropy `builtin`；精密任务应使用受控本地 JPL kernel |
| 坐标转换 | 依赖部署环境的 IERS/EOP 数据有效期 |
| 热功率 | 单节点辐射热平衡，不含结构传导、电池和 MPPT |
| Access | 固定 WGS-84 地面点与固定 VVLH 视场；不含地形、大气折射、云量和姿态机动过程 |

“HPOP”表示可配置的高阶数值外推架构，不代表一个脱离系数文件、EOP、星历、大气和初始状态定义的固定精度等级。

## 测试与复现

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

测试覆盖：

- OE/RV 正常和圆/赤道奇异轨道往返；
- TwoBody 周期闭合、J2 能量守恒和 HPOP/J2 基线一致性；
- Vallado SGP4 官方验证向量；
- GCRS/ITRS 位置与速度往返；
- EGM2008 元数据、C20→J2 退化、势函数梯度和实际高阶 HPOP 外推；
- 解析太阳与内置星历方向、遮挡、Beta 角和 SRP；
- 姿态守恒量、热功率趋势和 Access 边界细化。

## 数据与开源依赖

- [python-sgp4](https://pypi.org/project/sgp4/)：Vallado SGP4/SDP4 实现；
- [Astropy](https://docs.astropy.org/en/stable/coordinates/) / ERFA：时间、天体位置和参考系转换；
- [SciPy](https://docs.scipy.org/doc/scipy/)：DOP853、旋转、插值和求根；
- [ICGEM](https://icgem.gfz.de/tom_longtime)：EGM2008 系数来源。

更详细的模型适用范围和方案选择见：

- [模型精度与数据契约](docs/model-fidelity.md)
- [开源实现调研与选型](docs/open-source-evaluation.md)
- [EGM2008 数据来源与哈希](src/ntu_space_dynamics/data/gravity/README.md)
