import traceback
try:
    import app
    print("IMPORTED APP WITHOUT ERRORS")
except Exception as e:
    with open('error.txt', 'w') as f:
        f.write(traceback.format_exc())
