import duckdb 
con = duckdb.connect()


#Make practice source files: export the product list from raw_sales.csv as JSON
con.sql("""
COPY(
    SELECT DISTINCT product_name, category, unit_price
    FROM read_csv('raw_sales.csv')
    ORDER BY product_name
)  TO 'products.json' (FORMAT JSON, ARRAY true)
""")
print("products.json created")

#Make a customers table in PostgreSQL
con.sql("ATTACH 'dbname=postgres host=localhost' AS pg(TYPE postgres)")
con.sql("""
CREATE OR REPLACE TABLE pg.customers AS
SELECT DISTINCT customer_name, city, region
FROM read_csv('raw_sales.csv')
ORDER BY customer_name        
""")
print("Customers created in PostgreSQL")

