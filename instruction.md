# hosting

# Make Sure that you have updated the hosting os and install nginx, uv, bun

### Mostly it will be a unix like system
## debain based system
```bash
sudo apt update && sudo apt upgrade
```

## fedora based system
```bash
sudo dnf update && sudo dnf upgrade
```

## install uv for unix like system command
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## install bun for unix like system command
```bash
curl -fsSL https://bun.sh/install | bash
```


# Setting up the project
## first clone the repo
```bash
git clone https://github.com/Timebom/qubuzz.git
```

## change directory into qubuzz
```bash
cd qubuzz
```

## create and paste the context of the .env files to qubuzz directory and apps/web directory
```bash
nano .env
```

## initiate the project
```bash
uv sync
cd apps/web
bun install
```

### inside the apps/web directory 
```bash
bun --bun run build
```

### make the background process
```bash
ls
```
### if the directory is web/ then
```bash
./run.sh&
```

## wait

## run the backend now goto qubuzz directory
```bash
cd ../..
./run.sh&
```
