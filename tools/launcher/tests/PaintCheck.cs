// Exercise the actual compiled controls without ever running Main, OnShown or the service.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class PaintCheck {
    const BindingFlags Private = BindingFlags.NonPublic | BindingFlags.Instance;
    static string stage = "initialization";
    static int drawCount, fontCount, errors, cycles, browsers;
    static readonly HashSet<string> seen = new HashSet<string>();
    static readonly string here = AppDomain.CurrentDomain.BaseDirectory;
    static void Require(bool success,string reason) {
        if (!success) throw new InvalidOperationException(reason);
    }
    static void Failure(string action,Exception e) {
        while(e is TargetInvocationException && e.InnerException != null) e=e.InnerException;
        errors++;
        string kind=action+" "+e.GetType().Name;
        if(!seen.Add(kind)) return;
        Console.WriteLine("FAIL "+stage+" "+kind+" "+e.Message);
        Console.WriteLine(e.StackTrace);
    }
    static void Draw(Control ctl, string name) {
        string original=stage;
        stage=stage+" / "+name;
        try {
            IntPtr handle=ctl.Handle;
            Require(handle!=IntPtr.Zero && !ctl.Visible,"Unexpected handle/visibility");
            using (Bitmap bmp = new Bitmap(ctl.Width,ctl.Height,PixelFormat.Format32bppArgb)) {
                ctl.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                drawCount++;
            }
        } catch (Exception ex) { Failure("DrawToBitmap",ex); }
        // DrawToBitmap can return success after a thread-level exception.
        // Independently verify each assigned font, including non-visible details.
        try {
            Require(ctl.Font.GetHeight(96f)>0,"zero font height");
            fontCount++;
        } catch (Exception ex) { Failure("Font.GetHeight",ex); }
        stage=original;
    }
    static void CheckControls(Form form, Type type) {
        Require(!form.Visible && type.GetField("service",Private).GetValue(form)==null && browsers==0,
            "Unexpected visible window, service or browser");
        Draw(form,"LauncherForm");
        foreach(Control ctl in form.Controls) {
            string name=ctl.GetType().Name;
            foreach(FieldInfo f in type.GetFields(Private))
                if (Object.ReferenceEquals(f.GetValue(form),ctl)) {name+="."+f.Name;break;}
            Draw(ctl,name);
        }
        cycles++;
    }
    static void DpiMessage(Form form,Type type,int dpi) {
        IntPtr suggested=Marshal.AllocHGlobal(16);
        try {
            Marshal.Copy(new int[]{0,0,488*dpi/96,282*dpi/96},0,suggested,4);
            Message message=Message.Create(form.Handle,0x02e0,(IntPtr)(dpi | dpi<<16),suggested);
            type.GetMethod("WndProc",Private).Invoke(form,new object[]{message});
        } finally {Marshal.FreeHGlobal(suggested);}
    }
    static void Run(string filename) {
        Assembly app=Assembly.LoadFile(Path.Combine(here,filename));
        Type t=app.GetType("AlterEgo.LauncherForm",true);
        Type p=app.GetType("AlterEgo.Phase",true);
        Type problem=app.GetType("AlterEgo.Problem",true);
        MethodInfo scale=t.GetMethod("ApplyScale",Private);
        MethodInfo present=t.GetMethod("Present",Private);
        Action<string> blocked=delegate(string unused){browsers++;throw new InvalidOperationException("Blocked browser");};
        for (int round=0;round<2;round++) {
            stage="constructor / round "+round;
            using(EventWaitHandle wake=new EventWaitHandle(false,EventResetMode.AutoReset))
            using(Form form=(Form)Activator.CreateInstance(t,Private,null,new object[]{here,wake,blocked},null)) {
                int before=errors;
                stage="initial handle";
                IntPtr handle=form.Handle;
                using(Graphics screen=form.CreateGraphics())Console.WriteLine("Round "+round+" initial DPI "+screen.DpiY);
                CheckControls(form,t);
                Console.WriteLine("initial paint failures "+(errors-before));
                foreach(int dpi in new[]{96,96,120,120,144,168,192,192,240,288,144,96,96}) {
                    int prior=errors;
                    stage="round "+round+" DPI "+dpi;
                    if(round==0) scale.Invoke(form,new object[]{dpi});
                    else DpiMessage(form,t,dpi);
                    CheckControls(form,t);
                    foreach(string state in new[]{"Checking","Starting","Opening","Online","BrowserError","Failed","Stopping"}) {
                        stage="round "+round+" DPI "+dpi+" "+state;
                        object issue=null;
                        if(state=="Failed"||state=="BrowserError") {
                            issue=Activator.CreateInstance(problem,Private,null,
                                new object[]{"启动器测试","仅验证界面重绘，不启动服务。","T00"},null);
                        }
                        present.Invoke(form,new object[]{Enum.Parse(p,state), issue});
                        if(state=="Failed")t.GetMethod("ToggleReport",Private).Invoke(form,null);
                        CheckControls(form,t);
                    }
                    Console.WriteLine("  DPI "+dpi+" failures "+(errors-prior));
                }
                stage="close round "+round;
                form.Close();
                Require(form.IsDisposed,"Form was not disposed");
                Console.WriteLine("Hidden form closed and disposed");
            }
        }
    }
    [STAThread] static int Main(string[] args) {
        try {
            Require(args.Length==1 && (args[0]=="original.exe" || args[0]=="candidate.exe"),"Pass a local test copy");
            Environment.SetEnvironmentVariable("ALTER_EGO_DATA",Path.Combine(here,"scratch"));
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException+=delegate(object sender,ThreadExceptionEventArgs e) {
                Failure("WinForms.ThreadException",e.Exception);
            };
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Run(args[0]);
        } catch(Exception e) { Failure("harness",e); }
        Console.WriteLine("SUMMARY cycles="+cycles+" draws="+drawCount+" validFonts="+fontCount+" errors="+errors+" browserCalls="+browsers);
        return errors==0 && browsers==0 && cycles==210?0:1;
    }
}
