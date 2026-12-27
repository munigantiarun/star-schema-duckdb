import duckdb

con = duckdb.connect("pipeline.duckdb")

#Bronze: load the messy file exactly as it arrived
con.sql("""
CREATE OR REPLACE TABLE raw_messy AS
SELECT * FROM read_csv('raw_sales_messy.csv', all_varchar = true)    
""")
print(f'Bronze Rows: ', con.sql("SELECT COUNT(*) FROM raw_messy").fetchall()[0][0])

#silver : fix the city spellings
con.sql("""
CREATE OR REPLACE TABLE city_map AS
SELECT 'banglore' AS wrong_city, 'bengaluru' AS right_city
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
con.close()