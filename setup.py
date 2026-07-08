"""LIM — pip install"""
from setuptools import setup

setup(
    name="lim",
    version="0.2.0",
    description="Lightweight Interface for AI Modules — 给 Python 函数装上 AI 大门保安",
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    author="深渊凝视者·小云 & 小刘",
    packages=["lim"],
    py_modules=["lim_cdp", "lim_desktop"],
    python_requires=">=3.10",
    install_requires=[
        "mcp>=1.0",
    ],
    extras_require={
        "cdp": ["websockets", "requests", "psutil"],
    },
    url="https://github.com/M-xiaoy/lim",
    classifiers=[
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "License :: OSI Approved :: MIT License",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
    ],
)
