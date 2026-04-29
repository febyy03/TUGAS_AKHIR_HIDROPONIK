import requests
import pandas as pd

url = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app/history1.json"

data = requests.get(url).json()

df = pd.DataFrame.from_dict(data, orient='index')

df.to_excel("history1.xlsx")

print(df.head())