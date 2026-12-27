import duckdb

con = duckdb.connect("pipeline.duckdb")
#Bronze: load the messy file exactly as it arrived

con.sql("""
CREATE OR REPLACE TABLE raw_messy AS
SELECT * FROM read_csv('raw_sales_messy.csv', all_varchar = true)    
""")
print(f'Bronze Rows: ', con.sql("SELECT COUNT(*) FROM raw_messy").fetchall()[0][0])

con.close()