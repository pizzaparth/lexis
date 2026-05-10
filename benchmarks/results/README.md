# Benchmark results

Written by `python benchmarks/run.py`. Do not edit by hand.

Each cell counts recoveries out of 3 seeds. 200 rows per dataset, at most 10 epochs of 9,600 evaluations.
Run on Apple M5, Python 3.15.2, NumPy 2.5.5.

| Law | Formula | 0% noise | 1% noise | 5% noise | 10% noise |
|---|---|---|---|---|---|
| Newton's second law | `F = m*a` | 3/3 | 3/3 | 3/3 | 3/3 |
| Kinetic energy | `E = 0.5*m*v^2` | 3/3 | 3/3 | 3/3 | 3/3 |
| Spring energy | `E = 0.5*k*x^2` | 3/3 | 3/3 | 3/3 | 3/3 |
| Ohm's law | `I = V/R` | 3/3 | 2/3 | 3/3 | 3/3 |
| Pendulum period | `T = 2*pi*sqrt(L/g)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Kepler's third law | `P = 2*pi*sqrt(a^3/mu)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Newtonian gravity | `F = G*m_1*m_2/r^2` | 3/3 | 3/3 | 3/3 | 3/3 |
| Ideal gas law | `p = n*R*T/V` | 3/3 | 3/3 | 3/3 | 3/3 |
| Thin lens | `f = 1/(1/d_1 + n/d_2)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Parallel resistors | `R = R_1*R_2/(R_1 + R_2)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Relativistic mass | `m = m_0/sqrt(1 - v^2/c^2)` | 3/3 | 0/3 | 0/3 | 0/3 |
| Relativistic velocity addition | `w = (u + v)/(1 + u*v/c^2)` | 1/3 | 1/3 | 1/3 | 0/3 |
| Gaussian density | `f = exp(-1*theta^2/2)/sqrt(2*pi)` | 3/3 | 2/3 | 1/3 | 0/3 |
| Radioactive decay | `N = N_0*exp(-1*t/tau)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Uniform acceleration | `s = v_0*t + 0.5*a*t^2` | 3/3 | 3/3 | 3/3 | 3/3 |
| Mechanical energy | `E = 0.5*m*v^2 + m*g*h` | 3/3 | 3/3 | 3/3 | 3/3 |
| Field of a point charge | `E_f = q/(4*pi*epsilon*r^2)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Lorentz force | `F = q*(E_f + v*B*sin(theta))` | 3/3 | 3/3 | 3/3 | 3/3 |
| Damped wave | `x = A*exp(-1*b*t)*cos(omega*t)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Distance between points | `d = sqrt((x_2 - x_1)^2 + (y_2 - y_1)^2)` | 2/3 | 0/3 | 0/3 | 1/3 |
| Bernoulli pressure | `p = p_0 + 0.5*rho*v^2` | 3/3 | 3/3 | 3/3 | 3/3 |
| Two-beam interference | `I = I_1 + I_2 + 2*sqrt(I_1*I_2)*cos(delta)` | 0/3 | 1/3 | 1/3 | 0/3 |
| Barometric formula | `n = n_0*exp(-1*m*g*x/(k*T))` | 3/3 | 3/3 | 3/3 | 3/3 |
| Centre of mass | `r = (m_1*r_1 + m_2*r_2)/(m_1 + m_2)` | 3/3 | 3/3 | 3/3 | 3/3 |
| Mean oscillator energy | `E = h*omega/(exp(h*omega/(k*T)) - 1)` | 2/3 | 3/3 | 0/3 | 0/3 |
| **All laws** | | **91%** | **84%** | **80%** | **77%** |

| System | 0% noise | 1% noise | 5% noise | 10% noise |
|---|---|---|---|---|
| Damped oscillator | 3/3 | 3/3 | 3/3 | 3/3 |
| Predator and prey | 3/3 | 3/3 | 3/3 | 3/3 |
| Van der Pol oscillator | 3/3 | 3/3 | 3/3 | 3/3 |
| Lorenz attractor | 3/3 | 3/3 | 3/3 | 0/3 |
| SIR epidemic | 3/3 | 3/3 | 1/3 | 1/3 |
| **All systems** | **100%** | **100%** | **87%** | **67%** |

| Variant, without noise | Recovered |
|---|---|
| Full search | 68 of 75 |
| Units ignored | 57 of 75 |
| Constants not fitted | 53 of 75 |

On 40 tables of pure noise, 0 results were labelled supported, 0 tentative, and 40 unsupported.

Of 272 law results labelled supported, 249 were the true law.
