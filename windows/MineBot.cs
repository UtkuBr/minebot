// MineBot başlatıcı: klasördeki taşınabilir Python ile Streamlit uygulamasını açar
// ve tarayıcıyı otomatik başlatır. Pencere kapatılınca uygulama da kapanır.
using System;
using System.Diagnostics;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Windows.Forms;

class MineBotLauncher
{
    static int Port = 8501;

    [STAThread]
    static int Main()
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.Title = "MineBot - ODTÜ Maden Müh. Yaz Stajı Asistanı (kapatmak için bu pencereyi kapatın)";
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, "python", "python.exe");
        string app = Path.Combine(root, "app.py");
        string env = Path.Combine(root, ".env");

        if (!File.Exists(app))
        {
            Fail("app.py bulunamadı.\n" +
                 "MineBot.exe dosyasını klasörün dışına taşımayın; klasörün tamamıyla birlikte çalışır.");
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
            var answer = MessageBox.Show(
                "MineBot bu bilgisayarda ilk kez çalıştırılıyor.\n\n" +
                "Python, gerekli kütüphaneler ve belge arama modeli bu klasöre indirilecek (yaklaşık 1,5 GB).\n" +
                "Masaüstüne bir MineBot kısayolu eklenir, bilgisayara başka bir şey kurulmaz. Devam edilsin mi?",
                "MineBot - İlk kurulum", MessageBoxButtons.OKCancel, MessageBoxIcon.Information);
            if (answer != DialogResult.OK) return 0;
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

        string portFile = Path.Combine(root, "python", ".port");
        if (AlreadyRunning(python))
        {
            Console.WriteLine("MineBot zaten çalışıyor, tarayıcı açılıyor...");
            int saved;
            if (File.Exists(portFile) && int.TryParse(File.ReadAllText(portFile), out saved)) Port = saved;
            OpenBrowser();
            return 0;
        }
        // 8501 başka bir programda kullanılıyorsa sıradaki boş kapı seçilir
        while (PortOpen() && Port < 8520) Port++;
        File.WriteAllText(portFile, Port.ToString());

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

        Process server = Process.Start(psi);
        Console.CancelKeyPress += (s, e) => { try { server.Kill(); } catch { } };
        AppDomain.CurrentDomain.ProcessExit += (s, e) => { try { if (!server.HasExited) server.Kill(); } catch { } };

        for (int i = 0; i < 120 && !server.HasExited; i++)
        {
            if (PortOpen())
            {
                Console.WriteLine("\nHazır: http://localhost:" + Port);
                Console.WriteLine("Kapatmak için bu pencereyi kapatın.\n");
                OpenBrowser();
                break;
            }
            Thread.Sleep(500);
        }

        server.WaitForExit();
        if (server.ExitCode != 0)
        {
            Console.WriteLine("\nUygulama bir hatayla kapandı. Yukarıdaki mesajı kontrol edin.");
            Console.WriteLine("Çıkmak için Enter'a basın.");
            Console.ReadLine();
        }
        return server.ExitCode;
    }

    static ProcessStartInfo PythonInfo(string python, string root, string arguments)
    {
        var psi = new ProcessStartInfo(python, arguments) { WorkingDirectory = root, UseShellExecute = false };
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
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

    static void OpenBrowser()
    {
        try { Process.Start("http://localhost:" + Port); } catch { }
    }

    static void Fail(string message)
    {
        MessageBox.Show(message, "MineBot", MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
