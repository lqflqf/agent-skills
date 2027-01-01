import sys

import idna


def encode(name):
    return idna.encode(name).decode()


def main():
    print(encode(sys.argv[1]))
