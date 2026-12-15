from flags import Flag
from delivery import measure


def main():
    for size in (1000, 10000, 100000):
        print(f"\nПользователей: {size}")
        for percent in (1, 5, 10, 25, 50, 100):
            print(f"{percent:3}% → {measure(Flag(True, percent), size=size)}")


if __name__ == "__main__":
    main()
