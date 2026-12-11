from pymongo import MongoClient
uri = "mongodb+srv://dakshvadodariya18:Dakshneet1824@cluster0.cv56rbm.mongodb.net/"
client = MongoClient(uri)
try:
    client.admin.command("ping")
    print("Connected successfully")
    client.close()

except Exception as e:
    raise Exception(
        "The following error occurred: ", e)