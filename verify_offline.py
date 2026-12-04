import ast
import json
from pathlib import Path

# Test 1: Analyst analyze_pac_series on synthetic decreasing PAC series
def test_analyst():
    from bots.analyst import AnalystBot
    analyst = AnalystBot("test", "Analyst", "blue", "analysis")
    synthetic_pac = [0.5, 0.45, 0.4, 0.35, 0.3, 0.25, 0.2, 0.15, 0.1, 0.08, 0.06, 0.05, 0.045, 0.04, 0.035]
    result = analyst.analyze_pac_series(synthetic_pac)
    print("Test 1 - Analyst PAC analysis:", result)
    assert result["converged"] == True, "Should converge"
    assert result["trend_slope"] < 0, "Should have negative trend"
    assert result["mean"] > 0, "Mean should be positive"
    print("✅ Test 1 passed")

# Test 2: Architect generate_sweep with 2x2 grid
def test_architect():
    from bots.architect import ArchitectBot
    architect = ArchitectBot("test", "Architect", "green", "planning")
    param_grid = {"n_modules": [2, 3], "lr": [0.01, 0.005]}
    sweep_path = architect.generate_sweep("test_sweep", param_grid)
    print("Test 2 - Sweep generated:", sweep_path)
    # Check config files exist
    configs_dir = Path("research/configs")
    json_files = list(configs_dir.glob("test_sweep_*.json"))
    assert len(json_files) == 4, f"Expected 4 config files, found {len(json_files)}"
    # Verify each config has required keys
    for f in json_files:
        cfg = json.load(open(f))
        assert "n_modules" in cfg and "lr" in cfg, f"Missing keys in {f}"
    print("✅ Test 2 passed")

# Test 3: Researcher summary parse on canned arXiv XML
def test_researcher():
    from bots.researcher import ResearcherBot
    researcher = ResearcherBot("test", "Researcher", "red", "research")
    canned_xml = """<?xml version=\"1.0\" encoding=\"UTF-8\"?><feed xmlns=\"http://www.w3.org/2005/Atom\"><entry><title>Physics-Informed Neural Networks for Conservation Laws</title><summary>Abstract text about neural networks...</summary><id>http://arxiv.org/abs/2301.00001</id><published>2023-01-01T00:00:00Z</published></entry></feed>"""
    # Mock arXiv fetch
    papers = []
    entries = canned_xml.split('<entry>')
    for entry in entries[1:]:
        if '</entry>' in entry:
            entry_content = entry.split('</entry>')[0]
            title = entry_content.split('<title>')[1].split('</title>')[0]
            summary = entry_content.split('<summary>')[1].split('</summary>')[0]
            link = entry_content.split('<id>')[1].split('</id>')[0]
            published = entry_content.split('<published>')[1].split('</published>')[0]
            papers.append({"title": title, "abstract": summary, "id": link, "published": published})
    # Use schedule_daily_fetch logic
    summary = researcher._summarize_paper(papers[0])
    experiment = researcher._propose_experiment(papers[0], summary)
    print("Test 3 - Researcher summary:", summary[:50])
    print("Test 3 - Experiment proposal:", experiment["hypothesis"])
    assert "Key idea:" in summary, "Summary should contain key idea"
    assert "hypothesis" in experiment, "Experiment should have hypothesis"
    print("✅ Test 3 passed")

# Test 4: Self-Improver validate_patch on trivial patch
def test_self_improver():
    from bots.self_improver import SelfImproverBot
    improver = SelfImproverBot("test", "SelfImprover", "purple", "improvement")
    # Create temporary target file
    test_file = Path("test_temp.py")
    test_file.write_text("import numpy as np\n\n# Existing code\ndef foo():\n    return 42\n")
    # Create patch
    patch_path = improver.propose_patch(str(test_file), "Add validation test")
    print("Test 4 - Patch created:", patch_path)
    # Validate patch
    valid = improver.validate_patch(str(patch_path))
    print("Test 4 - Validation result:", valid)
    assert valid == True, "Patch validation should pass"
    # Cleanup
    test_file.unlink()
    print("✅ Test 4 passed")

# Run all tests
if __name__ == "__main__":
    test_analyst()
    test_architect()
    test_researcher()
    test_self_improver()
    print("\nAll offline verification tests passed!")