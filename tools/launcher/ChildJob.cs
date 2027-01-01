using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace AlterEgo
{
    // An unnamed, non-inheritable job belongs only to this launcher. The browser
    // is opened by the launcher, outside the job. No process enumerations or PID
    // lookups. A restrictive host job may reject nesting, so keep the EOF path.
    internal static class ChildJob
    {
        private const uint KillOnJobClose = 0x2000;
        private const int ExtendedLimitInformation = 9;

        [StructLayout(LayoutKind.Sequential)]
        private struct BasicLimits
        {
            public long ProcessTime, JobTime;
            public uint Flags;
            public UIntPtr MinimumWorkingSet, MaximumWorkingSet;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass, SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct Limits
        {
            public BasicLimits Basic;
            public ulong ReadOps, WriteOps, OtherOps, ReadBytes, WriteBytes, OtherBytes;
            public UIntPtr ProcessMemory, JobMemory, PeakProcessMemory, PeakJobMemory;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        private static extern SafeFileHandle CreateJobObject(IntPtr attributes, string name);

        [DllImport("kernel32.dll")]
        private static extern bool SetInformationJobObject(SafeFileHandle job, int kind, ref Limits info, uint size);

        [DllImport("kernel32.dll")]
        private static extern bool AssignProcessToJobObject(SafeFileHandle job, IntPtr process);

        internal static SafeFileHandle Attach(Process child)
        {
            SafeFileHandle job = CreateJobObject(IntPtr.Zero, null);
            try
            {
                Limits info = new Limits();
                info.Basic.Flags = KillOnJobClose;
                if (!job.IsInvalid &&
                    SetInformationJobObject(job, ExtendedLimitInformation, ref info, (uint)Marshal.SizeOf(info)) &&
                    AssignProcessToJobObject(job, child.Handle))
                    return job;
            }
            catch (InvalidOperationException) { }
            catch (Win32Exception) { }
            job.Dispose();
            return null;
        }
    }
}
