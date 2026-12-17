"""risk.py's reading of test files: which lines declare a test, and which switch tests off or single one out"""
import unittest

from support import load

risk = load("risk")


class DeclarationTest(unittest.TestCase):
    def assertDeclares(self, path, line, name, following=""):
        self.assertEqual(risk.declaration(path, line, following), name, line)

    def assertNotDeclaration(self, path, line):
        self.assertIsNone(risk.declaration(path, line, ""), line)

    def test_python(self):
        self.assertDeclares("test/test_a.py", "    def test_login_rejects_expired_token(self):",
                            "test_login_rejects_expired_token")
        self.assertDeclares("tests/test_a.py", "async def test_fetch():", "test_fetch")
        self.assertDeclares("test/test_a.py", "    def testFoo(self):", "testFoo")
        for line in ("    # def test_old(self):", "def helper_test():", "class TestLogin:", "x = 'def test_x()'"):
            self.assertNotDeclaration("test/test_a.py", line)

    def test_javascript_and_typescript(self):
        for path in ("src/a.test.js", "src/a.spec.ts", "__tests__/a.tsx", "test/a.mjs"):
            self.assertDeclares(path, "  it('rejects an expired token', () => {", "rejects an expired token")
        self.assertDeclares("src/a.test.ts", 'test("adds", () => {', "adds")
        self.assertDeclares("src/a.test.ts", "it.each([[1, 2]])('adds %i', (a) => {", "adds %i")
        self.assertDeclares("src/a.test.ts", "test.each`", "test.each`")
        self.assertDeclares("src/a.test.ts", "test.concurrent('fetches', async () => {", "fetches")
        self.assertDeclares("src/a.test.ts", "it.concurrent.each([[1, 2]])('adds %i', async (a) => {", "adds %i")
        for line in ("it.skip('x', () => {", "it.todo('x')", "xit('x', () => {", "xtest('x')", "test.skip('x')",
                     "it.skipIf(true)('x', () => {", "test.concurrent.skip('x', async () => {",
                     "describe('login', () => {", "// it('x', () => {"):
            self.assertNotDeclaration("src/a.test.ts", line)

    def test_go(self):
        self.assertDeclares("pkg/login_test.go", "func TestLogin(t *testing.T) {", "TestLogin")
        self.assertNotDeclaration("pkg/login_test.go", "func helper(t *testing.T) {")

    def test_java_and_kotlin_take_the_name_from_the_next_line(self):
        self.assertDeclares("src/LoginTest.java", "    @Test", "rejectsExpired", "    void rejectsExpired() {")
        self.assertDeclares("src/LoginTest.kt", "@ParameterizedTest", "adds", "fun adds(a: Int) {")
        self.assertDeclares("src/LoginTest.java", "@Test", "@Test")
        self.assertNotDeclaration("src/LoginTest.java", "// @Test")

    def test_rust(self):
        self.assertDeclares("tests/login.rs", "#[test]", "rejects", "fn rejects() {")
        self.assertDeclares("tests/login.rs", "    #[tokio::test]", "fetches", "    async fn fetches() {")
        self.assertNotDeclaration("tests/login.rs", "#[ignore]")

    def test_ruby(self):
        self.assertDeclares("spec/login_spec.rb", "  it 'rejects an expired token' do", "rejects an expired token")
        self.assertDeclares("test/login_test.rb", "  def test_rejects", "test_rejects")
        self.assertDeclares("test/login_test.rb", '  test "rejects" do', "rejects")
        self.assertNotDeclaration("test/login_test.rb", "  item = 1")

    def test_other_languages_have_no_declarations(self):
        for path, line in (("test/LoginTests.cs", "[Fact]"), ("tests/LoginTest.php", "public function testLogin()"),
                           ("Tests/LoginTests.swift", "func testLogin() {")):
            self.assertNotDeclaration(path, line)


class MarkerTest(unittest.TestCase):
    def test_markers_that_switch_a_test_off_or_single_one_out(self):
        for path, line in (("test/test_a.py", "    @pytest.mark.skip(reason='flaky')"),
                           ("test/test_a.py", "@pytest.mark.skipif(sys.platform == 'win32', reason='x')"),
                           ("test/test_a.py", "@pytest.mark.xfail"),
                           ("test/test_a.py", "    @unittest.skip('later')"),
                           ("test/test_a.py", "@unittest.skipIf(True, 'x')"),
                           ("src/a.test.ts", "  it.skip('x', () => {"),
                           ("src/a.test.ts", "test.skip('x')"),
                           ("src/a.test.ts", "describe.skip('x', () => {"),
                           ("src/a.test.ts", "xit('x', () => {"),
                           ("src/a.test.ts", "xtest('x')"),
                           ("src/a.test.ts", "xdescribe('x', () => {"),
                           ("src/a.test.ts", "  it.only('x', () => {"),
                           ("src/a.test.ts", "describe.only('x', () => {"),
                           ("src/LoginTest.java", "    @Disabled"),
                           ("tests/login.rs", "#[ignore]"),
                           ("tests/login.rs", '#[ignore = "slow"]'),
                           ("pkg/login_test.go", '    t.Skip("flaky")'),
                           ("pkg/login_test.go", '\tt.Skipf("on %s", runtime.GOOS)'),
                           ("test/login_test.rb", "    skip 'later'"),
                           ("test/login_test.rb", "  xit 'x' do")):
            with self.subTest(line):
                self.assertTrue(risk.marker(path, line))

    def test_python_skips_for_a_whole_module_by_a_bare_decorator_and_from_inside_a_test(self):
        for line in ("pytestmark = pytest.mark.skip",
                     "pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='x')",
                     "pytestmark = [pytest.mark.slow, pytest.mark.xfail]",
                     '@skip("x")',
                     "    @skipIf(True, 'x')",
                     "    @skipUnless(db, 'x')",
                     "        self.skipTest('flaky')",
                     "        if not db: self.skipTest('no db')",
                     "        pytest.skip('no db')",
                     "pytest.skip('x', allow_module_level=True)"):
            with self.subTest(line):
                self.assertTrue(risk.marker("test/test_a.py", line))

    def test_javascript_skips_of_a_suite_from_inside_a_test_and_by_a_condition(self):
        for line in ("test.describe.skip('x', () => {",
                     "  this.skip()",
                     "    if (!db) this.skip();",
                     "it.skipIf(true)('real', () => { expect(f()).toBe(1) })",
                     "it.runIf(false)('x', () => {",
                     "test.skipIf(process.env.CI)('x', () => {",
                     "test.runIf(isLinux)('x', () => {",
                     "describe.skipIf(true)('x', () => {",
                     "describe.runIf(false)('x', () => {",
                     "test.concurrent.skip('x', async () => {"):
            with self.subTest(line):
                self.assertTrue(risk.marker("src/a.test.ts", line))

    def test_other_lines_are_no_markers(self):
        for path, line in (("test/test_a.py", "# @pytest.mark.skip"), ("test/test_a.py", "skip = True"),
                           ("src/a.test.ts", "it.todo('x')"), ("src/a.test.ts", "const only = 1"),
                           ("test/login_test.rb", "skipped = 1"),
                           ("test/test_a.py", "def skip_whitespace(text):"),
                           ("test/test_a.py", "    rest = skip_header(lines)"),
                           ("test/test_a.py", "    self.skipped = True"),
                           ("test/test_a.py", "    reader.skip(2)"),
                           ("test/test_a.py", "    # self.skipTest('later')"),
                           ("test/test_a.py", "pytestmark = pytest.mark.usefixtures('db')"),
                           ("src/a.test.ts", "it.each([[1, 2]])('adds %i', (a) => {"),
                           ("src/a.test.ts", "test.concurrent('fetches', async () => {"),
                           ("src/a.test.ts", "function skipIf(cond) {"),
                           ("src/a.test.ts", "const skipped = this.skipped"),
                           ("src/a.test.ts", "  reader.skip(2)"),
                           ("src/a.test.ts", "  // this.skip()")):
            with self.subTest(line):
                self.assertFalse(risk.marker(path, line))


class HunksTest(unittest.TestCase):
    def test_reads_the_names_git_quotes(self):
        # git quotes a name with ", \ or a control character even with core.quotepath=off, and writes the bytes it
        # has no letter escape for in octal
        for header, path in (('"a/tests/test_\\"x\\".py"', 'tests/test_"x".py'),
                             ('"a/tests/test_\\\\x.py"', "tests/test_\\x.py"),
                             ('"a/tests/test_\\tx\\001.py"', "tests/test_\tx\x01.py"),
                             ('"a/tests/caf\\303\\251.py"', "tests/café.py")):
            diff = (f"diff --git {header} {header}\ndeleted file mode 100644\nindex 1234567..0000000\n"
                    f"--- {header}\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-def test_a():\n-    pass\n")
            with self.subTest(header):
                self.assertEqual(list(risk.hunks(diff)), [(path, ["-def test_a():", "-    pass", ""])])

    def test_reads_plain_names_as_they_are(self):
        diff = ("diff --git a/tests/test x.py b/tests/test x.py\n--- a/tests/test x.py\t\n+++ b/tests/test x.py\t\n"
                "@@ -0,0 +1 @@\n+def test_a():\n")
        self.assertEqual(list(risk.hunks(diff)), [("tests/test x.py", ["+def test_a():", ""])])


if __name__ == "__main__":
    unittest.main()
