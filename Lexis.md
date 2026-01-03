# Lexis

## 1. Project Overview
Lexis is a scientific equation- and physical-law-discovery system. It takes experimental or simulated observations and searches for compact mathematical relationships that explain the data. It should go beyond curve fitting by assessing statistical and physical plausibility and testing generalization.

## 2. Core Objectives
- Discover mathematical expressions from numerical data.
- Support static relationships and dynamical systems.
- Combine symbolic regression, sparse model selection, and statistical inference.
- Use dimensional consistency and domain constraints to reject implausible candidates.
- Discover candidate ODEs, with PDE discovery as an advanced extension.
- Produce interpretable equations with diagnostics and reproducible experiments.

## 3. Functional Requirements

### 3.1 Data Ingestion and Preparation
- Import CSV and common tabular formats.
- Support independent variables, dependent variables, and multivariate observations.
- Handle missing values, duplicates, and invalid measurements.
- Provide normalization/scaling while retaining reversible transformations.
- Support train, validation, and test splits.
- Support noisy observations and configurable measurement uncertainty.
- Record units, variable descriptions, provenance, and dataset license.
- Generate synthetic datasets from known equations.

### 3.2 Mathematical Expression Representation
- Represent candidate equations as expression trees or DAGs.
- Support constants, variables, arithmetic operators, and configurable function sets.
- Include exp, log, sin, cos, tanh, square root, and valid powers.
- Implement expression simplification and canonicalization.
- Detect invalid domains, division by zero, and non-finite values.
- Track expression complexity and description length.

### 3.3 Symbolic Regression
- Search for expressions that fit observed data.
- Implement genetic programming or another evolutionary search strategy.
- Support mutation, crossover, selection, and elitism where applicable.
- Penalize complexity and maintain a Pareto frontier of fit versus complexity.
- Configure operator sets and search budgets.
- Deduplicate equivalent or redundant candidates where feasible.
- Support deterministic runs through controlled random seeds.

### 3.4 Sparse Equation Discovery
- Implement sparse regression, including sequential thresholded least squares.
- Build candidate libraries from variables and nonlinear transformations.
- Support regularization and feature selection.
- Implement a SINDy-style workflow for dynamical-system discovery.
- Compare sparse-regression and symbolic-regression candidates.
- Measure coefficient stability across resampled datasets.

### 3.5 Dynamical-System Discovery
- Estimate derivatives from time-series observations using configurable numerical methods.
- Discover systems of coupled ODEs.
- Expose sensitivity of derivative estimation to noise.
- Reconstruct trajectories from discovered equations.
- Compare simulated trajectories with observations.
- Evaluate stability and long-horizon prediction behavior.
- Treat PDE discovery as an extension with spatial derivatives and boundary-condition metadata.

### 3.6 Physics-Informed Constraints
- Allow users to define variable units and dimensions.
- Check dimensional consistency of candidate expressions.
- Support known conservation laws and user-defined invariants.
- Allow explicit positivity, symmetry, and boundedness constraints.
- Support known constants and parameter ranges.
- Rank physical plausibility separately from data fit.
- Never silently assume a physical law; constraints must be explicit and inspectable.

### 3.7 Statistical Evaluation and Model Selection
- Evaluate fit with configurable metrics and held-out data.
- Support cross-validation and bootstrap resampling.
- Estimate parameter uncertainty where applicable.
- Detect sensitivity to noise and sampling choices.
- Penalize over-complex expressions.
- Compare candidates with baseline models.
- Report residual structure and potential systematic errors.

### 3.8 Hypothesis Generation and Verification
- Produce ranked candidate equations.
- Explain variables, operators, and fitted parameters.
- Show how candidates were generated and selected.
- Identify assumptions and constraints used.
- Provide residual plots and prediction comparisons.
- Test candidates on new initial conditions or held-out ranges.
- Export equations in mathematical and machine-readable formats.

### 3.9 Visualization and Experiment Management
- Plot observations against candidate predictions and visualize residuals.
- Compare candidate equations, parameter distributions, and complexity.
- For dynamical systems, visualize phase portraits and trajectories.
- Store configurations, seeds, dataset identity, and results.
- Support reproducible reruns and report generation.

### 3.10 Extensibility
- Pluggable operator libraries, search strategies, scoring functions, and domain constraints.
- Documented API for adding scientific domains.
- Simple configuration format or domain-specific language for experiments.

## 4. Architecture Requirements
Separate data ingestion, units/metadata, expression representation, candidate search, numerical evaluation, sparse regression/derivative estimation, physics constraints, statistical validation, visualization/reporting, and experiment tracking. Keep equation generation separate from evaluation and scientific validation.

## 5. Testing and Validation
- Recover known equations from clean synthetic datasets.
- Test robustness under increasing noise.
- Verify dimensional-analysis rejection of inconsistent candidates.
- Test recovery of simple ODE systems.
- Compare sparse regression against known reference systems.
- Evaluate false-discovery behavior on randomized data.
- Verify held-out prediction and trajectory reconstruction.
- Test deterministic reproducibility.
- Use benchmark datasets with documented provenance and licenses.

## 6. Non-Functional Requirements
- Prefer interpretable, compact equations over opaque predictors.
- Make search limits and stopping criteria explicit.
- Track numerical precision and invalid candidate handling.
- Expose uncertainty and failure cases; do not label every candidate a discovered law.
- Support local execution on ordinary hardware for baseline workloads.

## 7. Zero-Cost Constraint
- No paid software, APIs, subscriptions, cloud infrastructure, or cloud GPUs.
- Use open-source scientific-computing tools.
- Run baseline discovery workloads locally.
- Use synthetic data and public datasets with compatible licenses.
- No paid scientific databases or hosted model services.

## 8. Suggested Milestones
1. Data ingestion and synthetic-data generator.
2. Expression-tree representation and safe evaluator.
3. Baseline symbolic-regression search.
4. Complexity-aware ranking and Pareto frontier.
5. Sparse regression and SINDy-style discovery.
6. Dimensional analysis and user-defined constraints.
7. Statistical validation and uncertainty diagnostics.
8. ODE reconstruction and trajectory validation.
9. Visualization, experiment tracking, and reports.
10. PDE discovery and advanced search methods.

## 9. Definition of Done
The first complete release ingests a dataset, discovers and ranks candidate equations, evaluates them on held-out observations, rejects dimensionally invalid candidates when units are supplied, and generates a reproducible report explaining results and limitations.
