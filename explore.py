import pandas as pd
df = pd.read_csv("raw_sales.csv")
print(df.head(10))
print("Row count: ",len(df))