import { exec } from "child_process";
export const ExecuteCommandOnTerminal = (command: string): Promise<string> => {
  return new Promise((resolve, reject) => {
    exec(command, (error, stdout, stderr) => {
      if (error) {
        reject(`Error executing command: ${error.message}`);
        return;
      }
      if (stderr) {
        resolve(`Error output: ${stderr}`);
        return;
      }
      resolve(stdout);
    });
  });
};
