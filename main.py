from translator import translate, query_by_language_pair

# Single text
result = translate("Guten Morgen!", target_lang="EN-US")
print(result[0].text)

# Batch with a reporting tag
results = translate(
    ["Bonjour tout le monde.", "Wie geht es Ihnen?"],
    target_lang="EN-US",
    reporting_tag="demo-batch",
)
for r in results:
    print(r.text)

# Query the logged usage
df = query_by_language_pair()
print(df)
