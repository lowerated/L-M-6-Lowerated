from setuptools import setup, find_packages
import os

# Read the contents of the README file
with open(os.path.join(os.path.dirname(__file__), 'readme.md'), encoding='utf-8') as f:
    long_description = f.read()

setup(
    author='Muhammad Wisal',
    author_email='wisal@lowerated.com',
    description='Lowerated is an opensource library that allows you to rate any item in a statistically accurate way',
    long_description=long_description,
    long_description_content_type='text/markdown',
    url='http://lowerated.com/products/',
    name='lowerated',
    version='0.4.0',
    packages=find_packages(exclude=['tests']),
    package_data={'lowerated.rate': ['entities.json']},
    python_requires='>=3.9',
    install_requires=[
        'numpy',
        'pandas',
        'openpyxl',
        'requests',
        'torch',
        'transformers',
        'sentencepiece',
        'nltk>=3.8.2',
        'tqdm',
        'beautifulsoup4',
        'fuzzywuzzy',
        'selenium',
    ],
    extras_require={
        # the local decision model; its library needs Python 3.11 or newer
        'decider': ['strands-decider>=0.6,<0.7; python_version >= "3.11"'],
        'test': ['pytest'],
    },
    dependency_links=[],
)
