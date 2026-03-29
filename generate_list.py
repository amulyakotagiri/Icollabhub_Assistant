import pandas as pd
import os

# 1. Exact filename as it appears in your folder
file_path = 'Departments in sectors.xlsx' 

try:
    # Use read_excel for .xlsx files
    print(f"Reading {file_path}...")
    df = pd.read_excel(file_path)

    # 2. Extract names from all columns
    org_list = []
    for col in df.columns:
        # Drop empty cells and get unique values
        names = df[col].dropna().unique()
        for name in names:
            name = str(name).strip()
            # Filter out headers and short noise
            if name not in ['Department', "PSU's", 'Aviation', 'Health Care', 'PMSSY'] and len(name) > 3:
                # This cleans up the hidden '0x9d' characters from Excel
                clean_name = "".join(char for char in name if char.isprintable())
                org_list.append(clean_name)

    # 3. Save to organizations.txt
    with open('organizations.txt', 'w', encoding='utf-8') as f:
        unique_orgs = sorted(set(org_list))
        for org in unique_orgs:
            f.write(f"{org}\n")

    print(f"Success! Created 'organizations.txt' with {len(unique_orgs)} unique departments.")

except FileNotFoundError:
    print(f"Error: Could not find '{file_path}'.")
    print("Files currently in this folder are:")
    print(os.listdir()) # This shows you what the computer sees
except Exception as e:
    print(f"An error occurred: {e}")
    