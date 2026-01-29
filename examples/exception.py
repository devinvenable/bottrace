def inner(x):
    y = x * 2
    local_list = [1, 2, 3]
    raise ValueError("Oops")

def outer():
    z = 10
    inner(z)

if __name__ == "__main__":
    outer()