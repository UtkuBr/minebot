// MineBot başlatıcı: klasördeki taşınabilir Python ile Streamlit uygulamasını açar
// ve tarayıcıyı otomatik başlatır. Pencere kapatılınca uygulama da kapanır.
//
// Aynı kaynak iki exe üretir:
//   MineBot.exe          klasörün içindeki başlatıcı
//   MineBot-Kurulum.exe  içinde bütün dosyaları (paket.zip) taşıyan tek dosyalık kurulum
// Derleme: windows/derle.ps1
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

class MineBotLauncher
{
    static int Port = 8501;

    [DllImport("kernel32.dll")] static extern IntPtr GetConsoleWindow();
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int command);
    const int MinimizeWithoutFocus = 7;

    [STAThread]
    static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.Title = "MineBot - Yaz Stajı Asistanı (kapatmak için bu pencereyi kapatın)";
        if (args.Length > 0 && args[0] == "/kaldir")
            return StartUninstall(AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\'), args);
        if (args.Length > 1 && args[0] == "/kaldir-sil")
        {
            int result = Uninstall(args[1], args);
            DeleteSelf();
            return result;
        }

        using (Stream package = Assembly.GetExecutingAssembly().GetManifestResourceStream("paket.zip"))
            if (package != null) return Install(package, args);

        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, "python", "python.exe");
        string app = Path.Combine(root, "app.py");
        string env = Path.Combine(root, ".env");

        if (!File.Exists(app))
        {
            Fail("app.py bulunamadı.\n" +
                 "Zip dosyasını açtıysanız önce sağ tıklayıp \"Tümünü ayıkla\" deyin, sonra çıkan klasördeki MineBot.exe'yi çalıştırın.\n" +
                 "MineBot.exe klasörün dışına taşınmamalıdır.");
            return 1;
        }

        // Model ve API anahtarı uygulamanın kendi ekranından seçilir, .env'e yazılır
        if (!File.Exists(env)) File.Copy(Path.Combine(root, ".env.example"), env);

        // Python ve kütüphaneler ilk açılışta bu klasöre indirilir
        if (!File.Exists(Path.Combine(root, "python", ".kurulum_tamam")))
        {
            string setup = Path.Combine(root, "kurulum.ps1");
            if (!File.Exists(setup))
            {
                Fail("Kurulum dosyası (kurulum.ps1) bulunamadı.");
                return 1;
            }
            // Kurulum exe'si onayı zaten almışsa ikinci kez sorulmaz
            if (Array.IndexOf(args, "/onaylandi") < 0 && !Confirm(root)) return 0;
            var setupProc = Process.Start(new ProcessStartInfo("powershell.exe",
                "-NoProfile -ExecutionPolicy Bypass -File \"" + setup + "\"")
            { WorkingDirectory = root, UseShellExecute = false });
            setupProc.WaitForExit();
            if (setupProc.ExitCode != 0)
            {
                Console.WriteLine("\nKurulum tamamlanamadı. Çıkmak için Enter'a basın.");
                Console.ReadLine();
                return 1;
            }
        }

        AddShortcut(root);
        RegisterUninstall(root.TrimEnd('\\'));

        string portFile = Path.Combine(root, "python", ".port");
        if (AlreadyRunning(python))
        {
            Console.WriteLine("MineBot zaten açık, tarayıcıda gösteriliyor...");
            int saved;
            if (File.Exists(portFile) && int.TryParse(File.ReadAllText(portFile), out saved)) Port = saved;
            OpenBrowser();
            return 0;
        }
        // 8501 başka bir programda kullanılıyorsa sıradaki boş kapı seçilir
        while (PortOpen() && Port < 8520) Port++;
        File.WriteAllText(portFile, Port.ToString());

        Console.WriteLine("MineBot hazırlanıyor. Bu pencerede bir şey yapmanız gerekmez;");
        Console.WriteLine("sayfa birazdan tarayıcıda kendiliğinden açılacak.\n");
        Console.WriteLine("Model ve belgeler kontrol ediliyor... (ilk açılışta uzun sürebilir)");
        var prep = Process.Start(PythonInfo(python, root, "-m src.hazirla"));
        prep.WaitForExit();
        if (prep.ExitCode != 0)
        {
            Console.WriteLine("\nHazırlık tamamlanamadı. Yukarıdaki mesajı kontrol edin. Çıkmak için Enter'a basın.");
            Console.ReadLine();
            return 1;
        }

        Console.WriteLine("MineBot başlatılıyor... (ilk açılış 10-30 sn sürebilir)");
        var psi = PythonInfo(python, root,
            "-m streamlit run app.py --server.port " + Port +
            " --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false");
        // Embedding modeli klasörde hazırsa internetten tekrar kontrol edilmesin
        if (Directory.Exists(Path.Combine(root, "models")))
            psi.EnvironmentVariables["HF_HUB_OFFLINE"] = "1";

        // Streamlit'in kendi İngilizce açılış yazısı gösterilmez; hatalar (stderr) görünür kalır
        psi.RedirectStandardOutput = true;
        Process server = Process.Start(psi);
        server.OutputDataReceived += (s, e) => { };
        server.BeginOutputReadLine();
        Console.CancelKeyPress += (s, e) => { try { server.Kill(); } catch { } };
        AppDomain.CurrentDomain.ProcessExit += (s, e) => { try { if (!server.HasExited) server.Kill(); } catch { } };

        Thread enter = null;
        for (int i = 0; i < 120 && !server.HasExited; i++)
        {
            if (PortOpen())
            {
                Console.WriteLine("\n============================================================");
                Console.WriteLine(" MineBot hazır ve tarayıcınızda açılıyor.\n");
                Console.WriteLine(" Sayfa açılmadıysa bu pencerede Enter'a basın");
                Console.WriteLine(" ya da şu adresi tarayıcıya yazın: http://localhost:" + Port + "\n");
                Console.WriteLine(" MineBot'u kullanırken bu pencere açık kalmalı.");
                Console.WriteLine(" Kapatmak için bu pencereyi kapatın.");
                Console.WriteLine("============================================================\n");
                enter = new Thread(() =>
                {
                    while (Console.ReadLine() != null && !server.HasExited) OpenBrowser();
                }) { IsBackground = true };
                enter.Start();
                // Tarayıcı öne gelir, bu pencere görev çubuğuna iner
                if (OpenBrowser())
                {
                    Thread.Sleep(1500);
                    ShowWindow(GetConsoleWindow(), MinimizeWithoutFocus);
                }
                break;
            }
            Thread.Sleep(500);
        }

        server.WaitForExit();
        if (server.ExitCode != 0)
        {
            Console.WriteLine("\nUygulama bir hatayla kapandı. Yukarıdaki mesajı kontrol edin.");
            Console.WriteLine("Çıkmak için Enter'a basın.");
            if (enter != null) enter.Join(); else Console.ReadLine();
        }
        return server.ExitCode;
    }

    static bool Confirm(string folder)
    {
        return MessageBox.Show(
            "MineBot bu bilgisayarda ilk kez çalıştırılıyor.\n\n" +
            "Python, gerekli kütüphaneler ve belge arama modeli şu klasöre indirilecek (yaklaşık 1,5 GB):\n" + folder + "\n\n" +
            "Masaüstüne bir MineBot kısayolu eklenir, bilgisayara başka bir şey kurulmaz.\n" +
            "İstediğinizde Windows'un Yüklü uygulamalar listesinden kaldırabilirsiniz. Devam edilsin mi?",
            "MineBot - İlk kurulum", MessageBoxButtons.OKCancel, MessageBoxIcon.Information) == DialogResult.OK;
    }

    // Dosyaları kullanıcı klasöründeki MineBot'a (ya da verilen klasöre) çıkarıp başlatıcıyı açar.
    // .env ve kullanıcının eklediği belgeler pakette olmadığı için yeniden kurulumda korunur.
    static int Install(Stream package, string[] args)
    {
        string root = args.Length > 0 ? Path.GetFullPath(args[0]) :
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "MineBot");
        string launcher = Path.Combine(root, "MineBot.exe");
        if (args.Length == 0 && !File.Exists(launcher) && !Confirm(root)) return 0;
        try
        {
            if (!AlreadyRunning(Path.Combine(root, "python", "python.exe")))
            {
                Console.WriteLine("Dosyalar çıkarılıyor: " + root);
                using (var zip = new ZipArchive(package, ZipArchiveMode.Read))
                    foreach (var entry in zip.Entries)
                    {
                        string target = Path.Combine(root, entry.FullName.Replace('/', '\\'));
                        if (entry.Name == "") { Directory.CreateDirectory(target); continue; }
                        Directory.CreateDirectory(Path.GetDirectoryName(target));
                        entry.ExtractToFile(target, true);
                    }
            }
            Process.Start(new ProcessStartInfo(launcher, "/onaylandi") { WorkingDirectory = root, UseShellExecute = true });
            return 0;
        }
        catch (Exception error)
        {
            Fail("Kurulum tamamlanamadı: " + error.Message + "\nMineBot açıksa kapatıp yeniden deneyin.");
            return 1;
        }
    }

    static ProcessStartInfo PythonInfo(string python, string root, string arguments)
    {
        var psi = new ProcessStartInfo(python, arguments) { WorkingDirectory = root, UseShellExecute = false };
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        // Hugging Face'in yan dosyaları da klasörün içinde kalsın, kaldırınca iz kalmasın
        psi.EnvironmentVariables["HF_HOME"] = Path.Combine(root, "models", ".hf");
        return psi;
    }

    // Kısayol bir kez eklenir; kullanıcı silerse geri gelmez, klasör taşınırsa yenilenir
    static void AddShortcut(string root)
    {
        string marker = Path.Combine(root, "python", ".kisayol");
        try
        {
            if (File.Exists(marker) && File.ReadAllText(marker) == root) return;
            string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic link = shell.CreateShortcut(Path.Combine(desktop, "MineBot.lnk"));
            link.TargetPath = Path.Combine(root, "MineBot.exe");
            link.WorkingDirectory = root;
            link.Description = "MineBot - Yaz Stajı Asistanı";
            link.Save();
            File.WriteAllText(marker, root);
            Console.WriteLine("Masaüstüne MineBot kısayolu eklendi.");
        }
        catch { Console.WriteLine("Masaüstü kısayolu eklenemedi; MineBot.exe ile açabilirsiniz."); }
    }

    // ─────────────── Kaldırma ───────────────

    const string Version = "1.1";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\MineBot";

    // Yalnızca MineBot'un kendi dosyaları silinir; klasöre konmuş başka dosyalara dokunulmaz
    static readonly string[] OwnFolders = { ".streamlit", "__pycache__", "data", "models", "python", "src", "tests", "vectordb", "website", "windows" };
    static readonly string[] OwnFiles = { ".dockerignore", ".env", ".env.example", ".gitattributes", ".gitignore", "app.py",
        "Belgeleri_Yeniden_Yukle.bat", "MineBot_Kaldir.bat", "docker-compose.yml", "Dockerfile", "kurulum.ps1",
        "odtu_emblem.png", "odtu_emblem_white.png", "README.md", "requirements.txt", "MineBot.exe" };

    // Ayarlar > Uygulamalar > Yüklü uygulamalar listesine eklenir (yönetici izni gerekmez)
    static void RegisterUninstall(string root)
    {
        try
        {
            string exe = "\"" + Path.Combine(root, "MineBot.exe") + "\"";
            using (var key = Registry.CurrentUser.CreateSubKey(UninstallKey))
            {
                key.SetValue("DisplayName", "MineBot");
                key.SetValue("DisplayVersion", Version);
                key.SetValue("Publisher", "MineBot");
                key.SetValue("DisplayIcon", Path.Combine(root, "MineBot.exe"));
                key.SetValue("InstallLocation", root);
                key.SetValue("UninstallString", exe + " /kaldir");
                key.SetValue("QuietUninstallString", exe + " /kaldir /sessiz");
                key.SetValue("EstimatedSize", 1500000, RegistryValueKind.DWord);
                key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
        }
        catch { }
    }

    // Çalışan exe kendini silemez; geçici klasördeki kopyası siler
    static int StartUninstall(string root, string[] args)
    {
        bool quiet = Array.IndexOf(args, "/sessiz") > 0;
        if (!quiet && MessageBox.Show(
            "MineBot bu bilgisayardan kaldırılacak:\n" + root + "\n\n" +
            "MineBot açıksa kapatılır. Eklediğiniz belgeler ve kayıtlı API anahtarı da silinir.\n" +
            "Saklamak istediğiniz belgeler varsa önce data klasöründen kopyalayın. Devam edilsin mi?",
            "MineBot - Kaldır", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.OK) return 0;
        try
        {
            string copy = Path.Combine(Path.GetTempPath(), "MineBot-Kaldir-" + Process.GetCurrentProcess().Id + ".exe");
            File.Copy(Assembly.GetExecutingAssembly().Location, copy, true);
            Process.Start(new ProcessStartInfo(copy, "/kaldir-sil \"" + root + "\"" + (quiet ? " /sessiz" : ""))
                { WorkingDirectory = Path.GetTempPath(), UseShellExecute = true });
            return 0;
        }
        catch (Exception error) { Fail("Kaldırma başlatılamadı: " + error.Message); return 1; }
    }

    static int Uninstall(string root, string[] args)
    {
        bool quiet = Array.IndexOf(args, "/sessiz") > 0;
        Console.Title = "MineBot - Kaldırılıyor";
        if (!File.Exists(Path.Combine(root, "app.py")) || !File.Exists(Path.Combine(root, "MineBot.exe")))
        {
            if (!quiet) Fail("MineBot bu klasörde bulunamadı:\n" + root);
            return 1;
        }
        Console.WriteLine("MineBot kaldırılıyor, lütfen bekleyin...");
        CloseRunning(root);

        string problem = null;
        foreach (string name in OwnFolders)
            problem = TryDelete(Path.Combine(root, name), true) ?? problem;
        // MineBot.exe en son silinir ki yarıda kalırsa kaldırma yeniden başlatılabilsin
        if (problem == null)
            foreach (string name in OwnFiles)
                problem = TryDelete(Path.Combine(root, name), false) ?? problem;

        if (problem != null)
        {
            if (!quiet) Fail("Bazı dosyalar silinemedi: " + problem + "\nBu klasörü kullanan programları kapatıp yeniden deneyin.");
            return 1;
        }
        bool leftovers = Directory.GetFileSystemEntries(root).Length > 0;
        if (!leftovers) TryDelete(root, true);
        RemoveShortcut(root);
        RemoveRegistration(root);

        if (!quiet)
            MessageBox.Show("MineBot kaldırıldı." +
                (leftovers ? "\n\nKlasörde MineBot'a ait olmayan dosyalar olduğu için klasör silinmedi:\n" + root : "") +
                "\n\nYerel model için Ollama kurduysanız o ayrı bir programdır, Yüklü uygulamalar listesinden ayrıca kaldırılır.",
                "MineBot", MessageBoxButtons.OK, MessageBoxIcon.Information);
        return 0;
    }

    // Geçici klasördeki kopya, kapandıktan birkaç saniye sonra silinir
    static void DeleteSelf()
    {
        try
        {
            Process.Start(new ProcessStartInfo("cmd.exe",
                "/c ping -n 3 127.0.0.1 >nul & del \"" + Assembly.GetExecutingAssembly().Location + "\"")
                { CreateNoWindow = true, UseShellExecute = false });
        }
        catch { }
    }

    static void CloseRunning(string root)
    {
        int self = Process.GetCurrentProcess().Id;
        foreach (string name in new[] { "MineBot", "python" })
            foreach (var process in Process.GetProcessesByName(name))
                try
                {
                    if (process.Id != self && process.MainModule.FileName.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase))
                    {
                        process.Kill();
                        process.WaitForExit(5000);
                    }
                }
                catch { }
    }

    // Kapanan programın dosyaları kısa süre kilitli kalabildiği için birkaç kez denenir
    static string TryDelete(string path, bool folder)
    {
        for (int attempt = 0; ; attempt++)
        {
            try
            {
                if (folder && Directory.Exists(path)) DeleteFolder(new DirectoryInfo(path));
                if (!folder && File.Exists(path)) { File.SetAttributes(path, FileAttributes.Normal); File.Delete(path); }
                return null;
            }
            catch (Exception error)
            {
                if (attempt == 9) return error.Message;
                Thread.Sleep(1000);
            }
        }
    }

    // Salt okunur dosyalar da silinir; bağlantı (junction) klasörlerin yalnızca kendisi kaldırılır, hedefine girilmez
    static void DeleteFolder(DirectoryInfo folder)
    {
        if ((folder.Attributes & FileAttributes.ReparsePoint) == 0)
        {
            foreach (var file in folder.GetFiles())
            {
                if (file.IsReadOnly) file.IsReadOnly = false;
                file.Delete();
            }
            foreach (var child in folder.GetDirectories()) DeleteFolder(child);
            folder.Attributes = FileAttributes.Directory;
        }
        folder.Delete();
    }

    static bool SamePath(string a, string b)
    {
        return a != null && string.Equals(a.TrimEnd('\\'), b.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
    }

    // Başka bir klasördeki MineBot'un kısayolu ve kaydı korunur
    static void RemoveShortcut(string root)
    {
        try
        {
            string path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "MineBot.lnk");
            if (!File.Exists(path)) return;
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            if (SamePath((string)shell.CreateShortcut(path).TargetPath, Path.Combine(root, "MineBot.exe"))) File.Delete(path);
        }
        catch { }
    }

    static void RemoveRegistration(string root)
    {
        try
        {
            bool own;
            using (var key = Registry.CurrentUser.OpenSubKey(UninstallKey))
                own = key != null && SamePath(key.GetValue("InstallLocation") as string, root);
            if (own) Registry.CurrentUser.DeleteSubKeyTree(UninstallKey);
        }
        catch { }
    }

    // Bu klasördeki Python açıksa MineBot çalışıyordur
    static bool AlreadyRunning(string python)
    {
        foreach (var process in Process.GetProcessesByName("python"))
        {
            try { if (string.Equals(process.MainModule.FileName, python, StringComparison.OrdinalIgnoreCase)) return true; }
            catch { }
        }
        return false;
    }

    static bool PortOpen()
    {
        try { using (var c = new TcpClient()) { c.Connect("127.0.0.1", Port); return true; } }
        catch { return false; }
    }

    static bool OpenBrowser()
    {
        try { Process.Start("http://localhost:" + Port); return true; } catch { return false; }
    }

    static void Fail(string message)
    {
        MessageBox.Show(message, "MineBot", MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
