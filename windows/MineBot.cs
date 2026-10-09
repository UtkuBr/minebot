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
    const int Port = 8501;

    [STAThread]
    static int Main()
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.Title = "MineBot - ODTÜ Maden Müh. Staj Asistanı (kapatmak için bu pencereyi kapatın)";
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

        if (!File.Exists(env) && File.Exists(Path.Combine(root, ".env.example")))
            File.Copy(Path.Combine(root, ".env.example"), env);

        if (!KeyLooksValid(env))
        {
            MessageBox.Show(
                "Groq API anahtarı henüz girilmemiş.\n\n" +
                "1) https://console.groq.com/keys adresinden ücretsiz anahtar alın.\n" +
                "2) Açılacak .env dosyasında GROQ_API_KEY= satırına yapıştırıp kaydedin.\n" +
                "3) MineBot.exe'yi tekrar çalıştırın.\n\n" +
                "Ayrıntılı anlatım: Detaylı Proje Raporu, Kurulum bölümü.",
                "MineBot - API anahtarı gerekli", MessageBoxButtons.OK, MessageBoxIcon.Information);
            Process.Start("notepad.exe", "\"" + env + "\"");
            return 0;
        }

        // Hafif pakette Python ve arama modeli yoktur: ilk açılışta bu klasöre indirilir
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
                "Python ve yerel arama modeli bu klasöre indirilecek (~3 GB, 10-20 dakika).\n" +
                "Bilgisayara başka bir şey kurulmaz. Devam edilsin mi?",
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

        if (PortOpen())
        {
            Console.WriteLine("MineBot zaten çalışıyor, tarayıcı açılıyor...");
            OpenBrowser();
            return 0;
        }

        Console.WriteLine("MineBot başlatılıyor... (ilk açılış 10-30 sn sürebilir)");
        var psi = new ProcessStartInfo(python,
            "-m streamlit run app.py --server.port " + Port +
            " --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false")
        {
            WorkingDirectory = root,
            UseShellExecute = false,
        };
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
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

    static bool KeyLooksValid(string envPath)
    {
        if (!File.Exists(envPath)) return false;
        string provider = "groq";
        string groqKey = "";
        foreach (string raw in File.ReadAllLines(envPath))
        {
            string line = raw.Trim();
            if (line.StartsWith("LLM_PROVIDER=")) provider = line.Substring(13).Trim().ToLowerInvariant();
            if (line.StartsWith("GROQ_API_KEY=")) groqKey = line.Substring(13).Trim();
        }
        // Yalnızca Groq için anahtar kontrolü yapılır; diğer sağlayıcılar kendi hatasını gösterir
        if (provider != "groq" && provider != "") return true;
        return groqKey.StartsWith("gsk_") && groqKey.Length > 20;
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
