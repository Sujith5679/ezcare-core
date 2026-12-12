using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

internal static class LoopbackDocker
{
    private static readonly HashSet<string> ContainerCommands = new HashSet<string>(StringComparer.Ordinal)
    {
        "cp", "exec", "inspect", "kill", "logs", "ls", "port", "ps", "pull", "restart", "rm",
        "start", "stop", "tag", "version", "wait"
    };

    private static readonly HashSet<string> CreateValueOptions = new HashSet<string>(StringComparer.Ordinal)
    {
        "--add-host", "--entrypoint", "--env", "--env-file", "--expose", "--health-cmd",
        "--health-interval", "--health-retries", "--health-start-interval", "--health-start-period", "--health-timeout",
        "--hostname", "--label", "--mount", "--name", "--network", "--network-alias",
        "--platform", "--restart", "--shm-size", "--user", "--volume", "--workdir",
        "-e", "-h", "-l", "-v", "-w"
    };

    private static readonly HashSet<string> CreateSwitches = new HashSet<string>(StringComparer.Ordinal)
    {
        "--init", "--interactive", "--no-healthcheck", "--tty", "-i", "-t"
    };

    private static int Main(string[] args)
    {
        string docker = Environment.GetEnvironmentVariable("EZCARE_REAL_DOCKER");
        if (String.IsNullOrEmpty(docker) || !Path.IsPathRooted(docker) || !File.Exists(docker))
        {
            Console.Error.WriteLine("The local Docker executable was not configured.");
            return 1;
        }

        if (!IsAllowed(args))
        {
            Console.Error.WriteLine("Unsupported local Supabase Docker command or create option.");
            return 1;
        }

        var startInfo = new ProcessStartInfo(docker, String.Join(" ", args.Select(Quote)))
        {
            UseShellExecute = false
        };
        using (Process child = Process.Start(startInfo))
        {
            child.WaitForExit();
            return child.ExitCode;
        }
    }

    private static bool IsAllowed(string[] args)
    {
        if (args.Length == 0)
            return false;
        switch (args[0])
        {
            case "create":
            case "run":
                return CheckContainerOptions(args);
            case "container":
                return args.Length > 1 && (ContainerCommands.Contains(args[1]) || IsProjectPrune(args));
            case "image":
                return args.Length > 1 && new[] { "inspect", "ls", "pull", "rm", "tag" }.Contains(args[1]);
            case "network":
                return args.Length > 1 && (new[] { "inspect", "ls", "rm" }.Contains(args[1])
                    || IsProjectPrune(args) || IsLocalNetworkCreation(args));
            case "volume":
                return args.Length > 1 && (new[] { "create", "inspect", "ls" }.Contains(args[1])
                    || IsDisposableVolumeRemoval(args));
            default:
                return ContainerCommands.Contains(args[0]);
        }
    }

    private static bool IsProjectPrune(string[] args)
    {
        if (args.Length != 5 || args[1] != "prune" || args[2] != "--force" || args[3] != "--filter")
            return false;
        return Regex.IsMatch(args[4], @"\Alabel=com\.supabase\.cli\.project=ezcare-core-(local|test-[0-9a-f]{10})\z");
    }

    private static bool IsDisposableVolumeRemoval(string[] args)
    {
        if (args[1] != "rm")
            return false;
        if (args.Length == 3)
            return Regex.IsMatch(args[2], @"\Asupabase_db_ezcare-core-test-[0-9a-f]{10}\z");
        string resetProject = Environment.GetEnvironmentVariable("EZCARE_DISPOSABLE_RESET_PROJECT");
        return args.Length == 4 && args[2] == "-f" && resetProject != null
            && Regex.IsMatch(resetProject, @"\Aezcare-core-test-[0-9a-f]{10}\z")
            && args[3] == "supabase_db_" + resetProject;
    }

    private static bool IsLocalNetwork(string value)
    {
        return Regex.IsMatch(value, @"\Asupabase_network_ezcare-core-(local|test-[0-9a-f]{10})\z");
    }

    private static bool IsLocalNetworkCreation(string[] args)
    {
        if (args.Length < 3 || args[1] != "create" || !IsLocalNetwork(args[args.Length - 1]))
            return false;
        for (int i = 2; i < args.Length - 1; i += 2)
        {
            if (args[i] != "--label" || i + 1 >= args.Length - 1 ||
                args[i + 1].StartsWith("-", StringComparison.Ordinal))
                return false;
        }
        return true;
    }

    private static bool CheckContainerOptions(string[] args)
    {
        bool isRun = args[0] == "run";
        for (int i = 1; i < args.Length; i++)
        {
            string option = args[i];
            if (option.Length != 0 && option[0] != '-')
                return true; // Docker treats the image and subsequent arguments as positional.
            if (CreateSwitches.Contains(option) || (isRun && option == "--rm"))
                continue;
            bool publish = !isRun && (option == "-p" || option == "--publish");
            if (!publish && !CreateValueOptions.Contains(option))
                return false;
            if (++i == args.Length || args[i].StartsWith("-", StringComparison.Ordinal))
                return false;
            if (option == "--network" && !IsLocalNetwork(args[i]))
                return false;
            if (publish)
            {
                Match mapping = Regex.Match(args[i], @"\A([1-9][0-9]{0,4}):([1-9][0-9]{0,4})(/udp|/tcp)?\z");
                if (!mapping.Success || Int32.Parse(mapping.Groups[1].Value) > 65535 ||
                    Int32.Parse(mapping.Groups[2].Value) > 65535)
                    return false;
                args[i] = "127.0.0.1:" + args[i];
            }
        }
        return false;
    }

    // A quoted Windows argv element doubles backslashes before a quote and before the closing quote.
    private static string Quote(string argument)
    {
        var quoted = new StringBuilder().Append('"');
        int slashes = 0;
        foreach (char character in argument)
        {
            if (character == '\\')
            {
                slashes++;
                continue;
            }

            if (character == '"')
                quoted.Append('\\', slashes + 1);
            quoted.Append('\\', slashes).Append(character);
            slashes = 0;
        }

        return quoted.Append('\\', slashes * 2).Append('"').ToString();
    }
}


