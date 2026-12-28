import duckdb

con = duckdb.connect("pipeline.duckdb")

#Bronze: load the messy file exactly as it arrived
con.sql("""
CREATE OR REPLACE TABLE raw_messy AS
SELECT * FROM read_csv('raw_sales_messy.csv', all_varchar = true)    
""")
print(f'Bronze Rows: ', con.sql("SELECT COUNT(*) FROM raw_messy").fetchall()[0][0])



#Bronze: load into product list from JSON
con.sql("""
CREATE OR REPLACE TABLE raw_products AS
SELECT * FROM read_json('products.json')
""")

print("Bronze products: ", con.sql("SELECT COUNT(*) FROM raw_products").fetchall()[0][0])


#Bronze: load the customers from PostgreSQL
con.sql("ATTACH 'dbname=postgres host=localhost' AS pg(TYPE postgres)")
con.sql("""
CREATE OR REPLACE TABLE pg.public.customers AS
SELECT DISTINCT customer_name, city, region
FROM read_csv('raw_sales.csv')
ORDER BY customer_name
""")
print("Bronze customers: ", con.sql("SELECT COUNT(*) FROM raw_customers").fetchall()[0][0])

#silver : fix the city spellings
con.sql("""
CREATE OR REPLACE TABLE city_map AS
SELECT 'bangalore' AS wrong_city, 'bengaluru' AS right_city
""")

print('City map rows: ', con.sql("SELECT COUNT(*) FROM city_map").fetchall()[0][0])

con.sql("""
CREATE OR REPLACE TABLE clean_text AS
WITH parts AS (
    SELECT
        r.*,
        COALESCE(m.right_city, LOWER(TRIM(r.city))) AS new_city,
        SPLIT_PART(TRIM(r.customer_name), ' ', 1)   AS first_name,
        SPLIT_PART(TRIM(r.customer_name), ' ', 2)   AS last_name
    FROM raw_messy r
    LEFT JOIN city_map m
        ON m.wrong_city = LOWER(TRIM(r.city))
)
SELECT
    * EXCLUDE (new_city, first_name, last_name)
      REPLACE (
        UPPER(LEFT(new_city, 1)) || SUBSTRING(new_city, 2) AS city,
        UPPER(LEFT(first_name, 1)) || LOWER(SUBSTRING(first_name, 2))
        || ' ' ||
        UPPER(LEFT(last_name, 1)) || LOWER(SUBSTRING(last_name, 2)) AS customer_name
      )
FROM parts
""")
print("Clean text rows: ", con.sql("SELECT COUNT(*) FROM clean_text").fetchall()[0][0])


con.sql("""
CREATE OR REPLACE TABLE clean_typed AS
WITH product_price AS (
    SELECT product_name,
           MAX(CAST(unit_price AS DECIMAL(12,2))) AS known_price
    FROM clean_text
    WHERE unit_price IS NOT NULL
    GROUP BY product_name
)
SELECT
    CAST(c.order_id AS INTEGER) AS order_id,
    CASE
        WHEN c.sale_date LIKE '%/%'
            THEN CAST(SPLIT_PART(c.sale_date, '/', 3) || '-' ||
                      SPLIT_PART(c.sale_date, '/', 2) || '-' ||
                      SPLIT_PART(c.sale_date, '/', 1) AS DATE)
        ELSE CAST(c.sale_date AS DATE)
    END AS sale_date,
    c.customer_name,
    c.city,
    c.region,
    c.product_name,
    c.category,
    c.store_name,
    c.channel,
    CAST(c.quantity AS INTEGER)                                  AS quantity,
    COALESCE(CAST(c.unit_price AS DECIMAL(12,2)), p.known_price) AS unit_price
FROM clean_text c
LEFT JOIN product_price p ON p.product_name = c.product_name
""")

print("Clean type rows: ", con.sql("SELECT COUNT(*) FROM clean_typed").fetchall()[0][0])


con.sql("""  
CREATE OR REPLACE TABLE clean_sales AS
WITH numbered AS(
    SELECT
        *,
        ROW_NUMBER() OVER(PARTITION BY order_id, ORDER BY order_id) AS row_num
    FROM clean_typed
)
SELECT * EXCLUDE(row_num)
FROM numbered
WHERE row_num = 1      
""")
print("Clean sales rows: ", con.sql("SELECT COUNT(*) FROM clean_sales").fetchall()[0][0])
print("Cities: ", con.sql("SELECT COUNT(DISTINCT city) FROM clean_sales").fetchall()[0][0])


#Gold: build the star_schema
##dim_store
con.sql("DROP TABLE IF EXISTS fact_sales")
con.sql("DROP TABLE IF EXISTS dim_store")
con.sql("""
CREATE TABLE dim_store(
    store_key INTEGER PRIMARY KEY,
    store_name VARCHAR NOT NULL UNIQUE,
    channel VARCHAR NOT NULL
)        
""")
con.sql("""
INSERT INTO dim_store(store_key, store_name, channel)
WITH stores AS(
    SELECT DISTINCT store_name, channel
    FROM clean_sales
)        
SELECT ROW_NUMBER() OVER (ORDER BY store_name), store_name, channel
FROM stores
""")
dim_store_row_count = con.sql("SELECT COUNT(*) FROM dim_store").fetchall()[0][0]
print("dim_store rows: ", dim_store_row_count)
print(con.sql("SELECT * FROM dim_store ORDER BY store_key").df())


#dim_customer

con.sql("DROP TABLE IF EXISTS dim_customer")
con.sql("""
CREATE TABLE dim_customer(
    customer_key INTEGER PRIMARY KEY,
    customer_name VARCHAR NOT NULL UNIQUE, 
    city VARCHAR NOT NULL,
    region VARCHAR NOT NULL
)     
""")
con.sql("""
INSERT INTO dim_customer (customer_key, customer_name, city, region)     
WITH customers AS(
    SELECT DISTINCT customer_name, city, region
    FROM raw_customers
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_name),
    customer_name,
    city,
    region
FROM customers
""")
print("dim_customer_row_count: ", con.sql("SELECT COUNT(*) FROM dim_customer").fetchall()[0][0])
print(con.sql("SELECT * FROM dim_customer").df())

#dim_product
con.sql("DROP TABLE IF EXISTS dim_product")
con.sql("""

CREATE TABLE dim_product(
    product_key INTEGER PRIMARY KEY,
    product_name VARCHAR NOT NULL UNIQUE,
    category VARCHAR NOT NULL
)
""")
con.sql("""
INSERT INTO dim_product(product_key, product_name, category)
WITH products AS(
    SELECT DISTINCT product_name, category FROM raw_products
)        
SELECT
    ROW_NUMBER() OVER (ORDER BY product_name) AS product_key,
    product_name,
    category
FROM products
ORDER BY product_key
""")
print("dim_product_rows: ", con.sql("SELECT COUNT(*) FROM dim_product").fetchall()[0][0])
print(con.sql("SELECT * FROM dim_product").df())

#dim_date
con.sql("DROP TABLE IF EXISTS dim_date")
con.sql("""
CREATE TABLE dim_date(
    date_key INTEGER PRIMARY KEY,
    calendar_date DATE NOT NULL UNIQUE,
    month_name VARCHAR(9) NOT NULL,
    calendar_year INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL
)        
""")
con.sql("""
INSERT INTO dim_date(date_key, calendar_date, month_name, calendar_year, fiscal_year)
WITH dates AS(
    SELECT CAST(day AS DATE) AS calendar_date
    FROM generate_series(
        (SELECT MIN(sale_date) FROM clean_sales),
        (SELECT MAX(sale_date) FROM clean_sales),
        INTERVAL '1 day'
    ) AS generated_days(day)
)    
SELECT
    EXTRACT(YEAR FROM calendar_date)*10000
        + EXTRACT (MONTH FROM calendar_date) * 100
        + EXTRACT (DAY FROM calendar_date),
    calendar_date,
    monthname(calendar_date),
    EXTRACT(YEAR FROM calendar_date),
    EXTRACT(YEAR FROM calendar_date + INTERVAL '4 months')
FROM dates
""")
print(con.sql("SELECT COUNT(*) FROM dim_date").fetchall()[0][0])

#fact_sales
con.sql("""
CREATE TABLE fact_sales(
    order_id INTEGER PRIMARY KEY,
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    customer_key INTEGER NOT NULL REFERENCES dim_customer(customer_key),
    product_key INTEGER NOT NULL REFERENCES dim_product(product_key),
    store_key INTEGER NOT NULL REFERENCES dim_store(store_key),
    quantity INTEGER NOT NULL,
    unit_price DECIMAL(12,2) NOT NULL,
    sales_amount DECIMAL(12,2) NOT NULL
)
""")
con.sql("""
INSERT INTO fact_sales(order_id, date_key, customer_key, product_key, store_key, quantity, unit_price, sales_amount)        
SELECT
    s.order_id, 
    d.date_key,
    c.customer_key,
    p.product_key,
    st.store_key,
    s.quantity,
    s.unit_price, 
    s.quantity * s.unit_price
FROM clean_sales s
LEFT JOIN dim_date d ON d.calendar_date = s.sale_date
LEFT JOIN dim_customer c ON c.customer_name = s.customer_name
LEFT JOIN dim_product p ON p.product_name = s.product_name
LEFT JOIN dim_store st ON st.store_name = s.store_name
""")
print("fact_sale_count: ", con.sql("SELECT COUNT(*) FROM fact_sales").fetchall()[0][0])


#final_check: silver and gold must match
silver = con.sql("SELECT COUNT(*), SUM(quantity * unit_price) FROM clean_sales").fetchall()[0]
gold = con.sql("SELECT COUNT(*), SUM(sales_amount) FROM fact_sales").fetchall()[0]
print("Silver: ", silver, "Gold: ", gold)

assert silver[0] == gold[0], "Row counts don't match"
assert silver[1] == gold[1], "Total sales don't match"

print("Pipeline Finished: all checks passed")


con.close()