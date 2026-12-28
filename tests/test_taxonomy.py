from repolens import taxonomy


def test_classify_source_extensions():
    assert taxonomy.classify("part1/lecture1/slides.tex") == taxonomy.SOURCE
    assert taxonomy.classify("README.md") == taxonomy.SOURCE
    assert taxonomy.classify("part3/lecture11/triangle.py") == taxonomy.SOURCE
    assert taxonomy.classify("docs/quickstart.rst") == taxonomy.SOURCE
    assert taxonomy.classify("requirements/dev.txt") == taxonomy.SOURCE
    assert taxonomy.classify("pyproject.toml") == taxonomy.SOURCE
    assert taxonomy.classify("tox.ini") == taxonomy.SOURCE
    assert taxonomy.classify("CHANGES") == taxonomy.SOURCE
    assert taxonomy.classify("docs/_static/theme.css") == taxonomy.SOURCE


def test_classify_derived_rules():
    assert taxonomy.classify("part1/lecture1/slides.log") == taxonomy.DERIVED
    assert taxonomy.classify("part1/lecture1/slides.pdf") == taxonomy.DERIVED
    assert taxonomy.classify("part3/lecture11/htmlcov/index.html") == taxonomy.DERIVED
    assert taxonomy.classify("part5/lecture20/buggy/a") == taxonomy.DERIVED
    assert taxonomy.classify("part1/lecture4/__pycache__/x.pyc") == taxonomy.DERIVED


def test_classify_assets_and_data():
    assert taxonomy.classify("part1/lecture1/arduino.png") == taxonomy.ASSET
    assert taxonomy.classify("part1/lecture1/Freebeer-1.2.pdf") == taxonomy.ASSET
    assert taxonomy.classify("part2/lecture9/diamonds.csv") == taxonomy.DATA
    assert taxonomy.classify("part4/lecture15/git.log") == taxonomy.DATA


def test_expand_rename_simple_and_braced():
    assert taxonomy.expand_rename("part1/{lecture1 => lecture2}/slides.tex") == "part1/lecture2/slides.tex"
    assert taxonomy.expand_rename("old/slides.tex => new/slides.tex") == "new/slides.tex"


def test_is_binary():
    assert taxonomy.is_binary("a/b/slides.pdf")
    assert not taxonomy.is_binary("a/b/slides.tex")


def test_normalize_path():
    assert taxonomy.normalize_path(".\\part1\\lecture1\\slides.tex") == "part1/lecture1/slides.tex"
