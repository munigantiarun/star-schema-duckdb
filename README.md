

# Electronics Sales Data Warehouse (Star Schema with DuckDB)

I turned one flat sales file into a star schema and used SQL to answer
8 business questions about revenue, products, customers and stores.

> The data is made-up sample data: 240 orders, July to October 2021.

## Tools
Python, DuckDB, SQL, pandas, Matplotlib, Jupyter

## Why a star schema?
In one flat table, details like a customer's city are repeated on every order, so a single missed update gives a wrong report without any error. A star schema stores each detail once, in a dimension table, so there's one place to fix it and one version of the truth. Queries stay simple too: it's always the fact table plus the dimensions you need.

![Flat table compared with a star schema](why_star_schema.png)


## Data model
![Star schema](sales_star_schema_four_dimensions.png)

**Grain:** one row in `fact_sales` is one order.

| Table | Rows | What it holds |
|---|---|---|
| fact_sales | 240 | Keys, quantity, unit price, sales amount |
| dim_customer | 12 | Customer, city, region |
| dim_product | 8 | Product, category |
| dim_store | 4 | Store, channel |
| dim_date | 123 | Calendar and fiscal year (starts 1 September) |

## Key findings
- October had the highest sales: ₹838,600.
- Laptops were the top category in both fiscal years.
- South was the top region (₹1,013,300), led by Bengaluru (₹381,700).
- Retail sold more in total (₹1,401,800), but the Online Store
  (₹1,007,200) was the biggest single store.

## How to run
1. Clone the repo and open the folder.
2. Install the packages: `pip install duckdb pandas matplotlib jupyter`
3. Run the notebooks in order, from `01` to `08`.

| Notebook | Purpose |
|---|---|
| 01_explore | Load the CSV and explore the data |
| 02 to 05 | Build the four dimension tables |
| 06_build_fact_sales | Build the fact table |
| 07_final_checks | Compare the fact table with the raw data |
| 08_data_visualisation | Answer the business questions |

**Interactive SQL walkthrough:** `top_category_per_fiscal_year_write_vs_run.html`
shows, step by step, how the "top category per fiscal year" query is written and
how it runs. Open it in any web browser, or in the VS Code integrated browser.

## Data quality checks
- Row count: 240 in both the raw and fact tables
- Total sales: ₹2,409,000 in both the raw and fact tables
- Every sale date has a match in `dim_date`

## What I learned
- How to choose the grain and separate facts from dimensions
- How surrogate, primary and foreign keys link the tables
- How to use CTEs and window functions for top-N questions

## Next steps
- Run the full build with one Python script
- Add automated data tests
- Build a dashboard
